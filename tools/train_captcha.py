#!/usr/bin/env python3
# tools/train_captcha.py - train a small CTC captcha model on labeled images
import argparse
import csv
import os
import random

CHARSET = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
BLANK = len(CHARSET)


def load_rows(labels_path, directory):
    rows = []
    with open(labels_path, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            path = os.path.join(directory, row["file"])
            if os.path.exists(path) and row.get("text"):
                rows.append((path, row["text"]))
    random.shuffle(rows)
    return rows


def encode(text):
    return [CHARSET.index(ch) if ch in CHARSET else 0 for ch in text]


def build_model(height=32, width=160):
    from tensorflow import keras
    from tensorflow.keras import layers

    inputs = keras.Input(shape=(height, width, 1))
    x = inputs
    for filters in (32, 64, 96):
        x = layers.Conv2D(filters, 3, padding="same", activation="relu")(x)
        x = layers.BatchNormalization()(x)
        x = layers.MaxPooling2D(2)(x)
    x = layers.Permute((2, 1, 3))(x)
    shape = x.shape
    x = layers.Reshape((shape[1], shape[2] * shape[3]))(x)
    x = layers.Bidirectional(layers.LSTM(96, return_sequences=True))(x)
    x = layers.Bidirectional(layers.LSTM(64, return_sequences=True))(x)
    outputs = layers.Dense(len(CHARSET) + 1, activation="softmax")(x)
    return keras.Model(inputs, outputs)


def decode(pred):
    text = ""
    last = -1
    for index in pred.argmax(axis=-1):
        index = int(index)
        if index != last and index != BLANK and index < len(CHARSET):
            text += CHARSET[index]
        last = index
    return text


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-d", "--dir", default="/storage/emulated/0/captcha")
    parser.add_argument("-l", "--labels", default="captcha_labels.csv")
    parser.add_argument("-o", "--out", default="captcha_model.keras")
    parser.add_argument("--height", type=int, default=32)
    parser.add_argument("--width", type=int, default=160)
    parser.add_argument("-e", "--epochs", type=int, default=30)
    parser.add_argument("-b", "--batch", type=int, default=32)
    args = parser.parse_args()

    import numpy as np
    from PIL import Image
    from tensorflow import keras

    rows = load_rows(args.labels, args.dir)
    if len(rows) < 20:
        raise SystemExit(f"need at least 20 labeled captchas, have {len(rows)}")
    images = np.zeros((len(rows), args.height, args.width, 1), dtype="float32")
    texts = []
    for index, (path, text) in enumerate(rows):
        img = Image.open(path).convert("L").resize((args.width, args.height))
        images[index] = np.asarray(img, dtype="float32")[..., None] / 255.0
        texts.append(text)

    model = build_model(args.height, args.width)
    model.compile(keras.optimizers.Adam(1e-3), loss=lambda y_true, y_pred: keras.ops.ctc_loss(
        y_true, y_pred, input_length=np.full((y_pred.shape[0],), y_pred.shape[1]),
        label_length=np.sum(y_true != -1, axis=1), blank_index=BLANK))

    def batcher():
        order = list(range(len(rows)))
        while True:
            random.shuffle(order)
            for start in range(0, len(order), args.batch):
                chunk = order[start:start + args.batch]
                max_len = max(len(texts[i]) for i in chunk)
                labels = np.full((len(chunk), max_len), -1, dtype="int32")
                for row, i in enumerate(chunk):
                    seq = encode(texts[i])
                    labels[row, :len(seq)] = seq
                yield images[chunk], labels

    steps = max(1, len(rows) // args.batch)
    model.fit(batcher(), steps_per_epoch=steps, epochs=args.epochs)
    model.save(args.out)
    print(f"[*] saved {args.out}")

    sample = model.predict(images[:5], verbose=0)
    for pred, (path, text) in zip(sample, rows[:5]):
        print(os.path.basename(path), "real", text, "model", decode(pred))


if __name__ == "__main__":
    main()
