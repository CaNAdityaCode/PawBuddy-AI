# 🐾 PawBuddy AI – Smart Pet Care and Booking Platform

PawBuddy AI is an AI-powered pet care and booking platform designed to connect pet owners with verified pet care service providers. It provides pet management, AI-based pet identification, pet care information and online booking facilities through a user-friendly website.

## 📌 Project Overview

PawBuddy AI aims to make pet care easier, safer and more accessible. Pet Parents can manage their pets, identify animal breeds using an AI model and find verified Pet Buddies for pet care services.

The platform also provides Pet Buddies with profile management facilities and allows administrators to manage platform activities and verify service providers.

## ✨ Key Features

### 1. User Authentication
- User registration and login.
- Separate roles for Pet Parents and Pet Buddies.
- Secure password hashing.
- Role-based dashboards.

### 2. AI-Based Pet Identification
- Capture a pet photo using a camera.
- Upload an existing pet image.
- Identify supported animal types and breeds.
- Display the predicted breed and confidence score.
- Provide related pet information.

### 3. Pet Parent Module
- Add and manage pet profiles.
- Upload pet photographs.
- Edit and delete pet details.
- View pet information, food, care and health guidance.

### 4. Pet Buddy Module
- Create and manage service provider profiles.
- Add experience and service details.
- Set location and service charges.
- Receive booking requests.

### 5. Booking Management
- Find and search Pet Buddies.
- View service provider profiles.
- Send and manage booking requests.
- Track booking status.

### 6. Payment Management
- Manage booking payment records.
- View payment history.
- Display payment results.

### 7. Reviews and Ratings
- Submit reviews for Pet Buddies.
- View customer feedback and ratings.

### 8. Administrator Module
- Administrator login.
- Manage Pet Buddy verification.
- Monitor platform activities.

## 🛠️ Technologies Used

| Technology | Purpose |
|---|---|
| Python | Backend programming |
| Flask | Web application framework |
| HTML | Website structure |
| CSS | Website styling |
| JavaScript | Frontend interaction |
| SQLite | Database management |
| TensorFlow / Keras | AI model development |
| MobileNetV2 | Image classification |
| Pillow | Image processing |
| NumPy | Numerical operations |

## 🧠 AI Model Information

PawBuddy AI uses a MobileNetV2-based transfer-learning model for pet image classification.

- Input image size: 224 × 224 pixels
- Model format: Keras (`.keras`)
- Test accuracy achieved during training: 96.93%
- Test loss: 0.1169
- Supported animal categories: Dog, Cat and Bird

The model predicts among its trained classes. Its confidence score is not a guarantee of identification accuracy and should not be treated as medical advice.

## 📂 Project Structure

```text
PawBuddy-AI/
│
├── models/
│   ├── pet_classifier.keras
│   ├── classes.json
│   └── README.md
│
├── templates/
│   ├── index.html
│   ├── login.html
│   ├── register.html
│   ├── dashboard.html
│   └── other HTML templates
│
├── css/
│   └── style.css
│
├── js/
│   └── app.js
│
├── app.py
├── auth.py
├── database.py
├── pet_info.json
├── requirements.txt
├── train_model.py
├── evaluate_model.py
├── check_duplicates.py
└── README.md
```

## ⚙️ Installation and Setup

### Prerequisites
- Python installed on your system.
- pip package manager.
- A code editor such as Visual Studio Code.

### Step 1: Clone the Repository

```bash
git clone https://github.com/CaNAdityaCode/PawBuddy-AI.git
```

### Step 2: Open the Project Folder

```bash
cd PawBuddy-AI
```

### Step 3: Create a Virtual Environment

```bash
python -m venv venv
```

### Step 4: Activate the Virtual Environment

For Windows:

```bash
venv\Scripts\activate
```

### Step 5: Install Dependencies

```bash
pip install -r requirements.txt
```

### Step 6: Run the Application

```bash
python app.py
```

Open the following address in your browser:

http://127.0.0.1:5000

## 🔐 Security Features

- Password hashing.
- User authentication.
- Role-based access control.
- File upload validation.
- Restricted access to user-specific pet information.

## 🚀 Future Scope

- Online payment gateway integration.
- Mobile application development.
- Appointment scheduling and reminders.
- Improved AI model accuracy and unknown-animal detection.
- Location-based Pet Buddy recommendations.
- Additional animal and breed support.

## ⚠️ Project Limitations

- AI identification is limited to the classes supported by the trained model.
- Model predictions are not veterinary diagnoses.
- Payment functionality may use simulated transactions rather than a live payment gateway.
- Production deployment requires additional security, privacy and server configuration.

## 👩‍💻 Developer

**Aditya – BCA Student**

Uttaranchal University, Dehradun

## 📄 Project Information

This project is developed as a Bachelor of Computer Applications (BCA) mini-project for academic purposes.

## 🔗 GitHub Repository

https://github.com/CaNAdityaCode/PawBuddy-AI

---

**PawBuddy AI – Care that feels like home. 🐾**
