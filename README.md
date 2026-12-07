# PawBuddy AI Starter

This starter implements website camera capture/upload and a Flask image-identification endpoint. It includes a MobileNetV2 transfer-learning training script.

## 1. Setup (Windows)

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

If TensorFlow installation fails on your Python version, use a TensorFlow-supported Python version (commonly Python 3.10 or 3.11, depending on the TensorFlow release) and reinstall in a fresh virtual environment.

## 2. Dataset folder format

Create one folder per supported breed/species under `dataset/train/`:

```text
dataset/
  train/
    dog_labrador/
    dog_german_shepherd/
    dog_golden_retriever/
    dog_pug/
    dog_beagle/
    dog_shih_tzu/
    dog_pomeranian/
    dog_indian_pariah/
    cat_persian/
    cat_siamese/
    cat_bengal/
    cat_maine_coon/
    cat_british_shorthair/
    cat_domestic_shorthair/
    bird_budgerigar/
    bird_cockatiel/
    bird_lovebird/
    bird_indian_ringneck/
    bird_african_grey/
```

Put correctly labelled images inside each folder. The folder name is the class label. Use varied images and avoid near-duplicate images across training and validation sets. Keep a separate test set that is never used during training or model selection.

Do not assume that a small number of images is enough. Aim for hundreds of varied, correctly labelled images per class where possible, and document dataset sources and licences.

## 3. Train the model

```bash
python train_model.py
```

The trained model and class list are saved in `models/`.

## 4. Run the website

```bash
python app.py
```

Open `http://127.0.0.1:5000` in your browser. Camera permission works on localhost; a deployed site needs HTTPS.

## Important limitations

- Before training, the website accepts a photo but tells you that the model is not ready.
- The confidence threshold in `app.py` is only a starting value. Calibrate it on a representative validation set; a softmax score is not a guaranteed probability of correctness.
- The starter classifier predicts one of the trained classes. It does not yet reliably detect arbitrary non-animal images or unknown breeds. Add a separately tested animal detector and out-of-distribution/unknown-class rejection before deployment.
- Individual pet recognition is NOT implemented in this starter. It requires multiple reference photos per registered pet, an embedding model, similarity matching, and a carefully validated rejection threshold. Add it as a separate phase.
- Do not use model predictions as medical advice or claim guaranteed identification.
- For a real service, add authentication, authorization, CSRF protection where applicable, rate limiting, secure upload storage, image privacy controls, and production server configuration. Do not run Flask debug mode in production.
