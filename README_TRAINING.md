Training images to a Keras model

Files added:
- `train.py` — trains a small CNN from images organized as `dataset/<class>/*.jpg`
- `requirements.txt` — packages to install

Quick start (create a virtual env first):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python "train.py" --data "dataset" --epochs 10 --img-size 160
```

Use `--dry-run` to inspect dataset and model summary without training.
