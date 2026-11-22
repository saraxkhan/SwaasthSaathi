"""OPTIONAL experiment (NOT run when this project was written): fine-tune DistilBERT as a token tagger.

Needs a machine with:  pip install torch transformers
Trains on the same synthetic labelled lines as ner_tagger.py (seen drugs) and evaluates field-level
on lines with held-out drugs, so the result can be compared with the logistic-regression tagger.
"""
import numpy as np
import torch
from transformers import AutoModelForTokenClassification, AutoTokenizer, Trainer, TrainingArguments

import ner_tagger as nt
import synth

MODEL = "distilbert-base-uncased"
L2I = {l: i for i, l in enumerate(nt.LABELS)}
tok = AutoTokenizer.from_pretrained(MODEL)


class DS(torch.utils.data.Dataset):
    def __init__(self, data):
        self.enc = tok([t for t, _ in data], is_split_into_words=True, truncation=True, padding="max_length",
                       max_length=48)
        self.labels = []
        for k, (_, labs) in enumerate(data):
            ids, prev, row = self.enc.word_ids(k), None, []
            for w in ids:
                row.append(-100 if w is None or w == prev else L2I[labs[w]])
                prev = w
            self.labels.append(row)

    def __len__(self):
        return len(self.labels)

    def __getitem__(self, i):
        item = {k: torch.tensor(v[i]) for k, v in self.enc.items()}
        item["labels"] = torch.tensor(self.labels[i])
        return item


def token_accuracy_report(trainer, ds):
    pred = trainer.predict(ds).predictions.argmax(-1)
    gold = np.array(ds.labels)
    mask = gold != -100
    out = {}
    for l, i in L2I.items():
        tp = ((pred == i) & (gold == i) & mask).sum(); fp = ((pred == i) & (gold != i) & mask).sum()
        fn = ((pred != i) & (gold == i) & mask).sum()
        p, r = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
        out[l] = round(float(2 * p * r / max(p + r, 1e-9)), 3)
    return out


if __name__ == "__main__":
    train = DS(nt.make_dataset(3000, synth.TRAIN_MEDS, 1))
    test = DS(nt.make_dataset(600, synth.TEST_MEDS, 99))
    model = AutoModelForTokenClassification.from_pretrained(MODEL, num_labels=len(nt.LABELS))
    args = TrainingArguments("distilbert_out", num_train_epochs=3, per_device_train_batch_size=32,
                             learning_rate=5e-5, report_to=[], save_strategy="no")
    trainer = Trainer(model=model, args=args, train_dataset=train)
    trainer.train()
    print("held-out-drug token F1 per label:", token_accuracy_report(trainer, test))
