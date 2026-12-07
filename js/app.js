
let cameraStream = null;
let selectedPhoto = null;
let identifiedPet = null;

// Start camera
async function startCamera() {
    try {
        if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
            throw new Error("Camera is not supported.");
        }

        cameraStream = await navigator.mediaDevices.getUserMedia({
            video: true
        });

        const video = document.getElementById("cameraPreview");
        video.srcObject = cameraStream;
        video.style.display = "block";

        document.getElementById("photoPreview").style.display = "none";
        document.getElementById("cameraMessage").style.display = "none";
        document.getElementById("feedingSection").style.display = "none";

        selectedPhoto = null;
        identifiedPet = null;

        document.getElementById("identifyResult").textContent =
            "Camera started successfully. Capture your pet's photo.";

    } catch (error) {
        document.getElementById("identifyResult").textContent =
            "Camera access failed. Please allow camera permission or upload a photo.";
    }
}


// Capture photo
async function capturePhoto() {
    const video = document.getElementById("cameraPreview");

    if (!cameraStream || video.videoWidth === 0) {
        alert("Please start the camera first.");
        return;
    }

    const canvas = document.getElementById("photoCanvas");

    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;

    canvas.getContext("2d").drawImage(video, 0, 0);

    const preview = document.getElementById("photoPreview");
    preview.src = canvas.toDataURL("image/jpeg");
    preview.style.display = "block";

    document.getElementById("cameraMessage").style.display = "none";
    video.style.display = "none";

    try {
        const blob = await new Promise(resolve =>
            canvas.toBlob(resolve, "image/jpeg")
        );

        if (!blob) {
            throw new Error("Photo capture failed.");
        }

        selectedPhoto = new File(
            [blob],
            "captured_pet.jpg",
            { type: "image/jpeg" }
        );

        document.getElementById("identifyResult").textContent =
            "Photo captured successfully. Ready for identification.";

    } catch (error) {
        document.getElementById("identifyResult").textContent =
            "Could not capture photo. Please try again.";
    }

    cameraStream.getTracks().forEach(track => track.stop());
    cameraStream = null;
    video.srcObject = null;
}


// Upload photo
document.getElementById("photoUpload").addEventListener("change", function(event) {
    const file = event.target.files[0];

    if (!file) return;

    if (!file.type.startsWith("image/")) {
        alert("Please select a valid image.");
        return;
    }

    selectedPhoto = file;
    identifiedPet = null;

    document.getElementById("feedingSection").style.display = "none";

    const preview = document.getElementById("photoPreview");
    preview.src = URL.createObjectURL(file);
    preview.style.display = "block";

    document.getElementById("cameraPreview").style.display = "none";
    document.getElementById("cameraMessage").style.display = "none";

    if (cameraStream) {
        cameraStream.getTracks().forEach(track => track.stop());
        cameraStream = null;
    }

    document.getElementById("identifyResult").textContent =
        "Image uploaded successfully. Ready for identification.";
});


// Identify animal using Flask AI model
async function identifyAnimal() {
    if (!selectedPhoto) {
        alert("Please capture or upload a pet photo first.");
        return;
    }

    const result = document.getElementById("identifyResult");
    const button = document.querySelector("#identify .identify-btn");

    button.disabled = true;
    identifiedPet = null;
    document.getElementById("feedingSection").style.display = "none";

    result.textContent = "PawBuddy AI is analysing your pet photo...";

    try {
        const formData = new FormData();
        formData.append("photo", selectedPhoto);

        const response = await fetch("/identify", {
            method: "POST",
            body: formData
        });

        const data = await response.json();

        if (!response.ok || !data.ok) {
            throw new Error(data.message || "Identification failed.");
        }

        result.replaceChildren();

        if (data.image_url) {
            const image = document.createElement("img");
            image.src = data.image_url;
            image.alt = "Uploaded pet";
            image.style.maxWidth = "180px";
            image.style.display = "block";
            image.style.margin = "10px auto";

            result.appendChild(image);
        }

        if (data.identified) {
            identifiedPet = {
                animal: data.animal,
                breed: data.breed_or_species
            };

            const heading = document.createElement("h3");
            heading.textContent = `Animal is: ${data.animal}`;
            result.appendChild(heading);

            const breed = document.createElement("p");
            breed.textContent = `Breed: ${data.breed_or_species}`;
            result.appendChild(breed);

            const confidence = document.createElement("p");
            confidence.textContent = `Confidence: ${data.confidence}%`;
            result.appendChild(confidence);

            const note = document.createElement("p");
            note.textContent =
                "Please review and confirm these details before saving your pet profile.";
            result.appendChild(note);

            document.getElementById("feedingSection").style.display = "block";

            document.getElementById("feedingResult").replaceChildren();

        } else {
            const heading = document.createElement("h3");
            heading.textContent = "Animal could not be identified confidently.";
            result.appendChild(heading);

            const message = document.createElement("p");
            message.textContent = data.message;
            result.appendChild(message);
        }

    } catch (error) {
        result.textContent = "Error: " + error.message;

    } finally {
        button.disabled = false;
    }
}


// Generate personalised feeding plan
document.getElementById("feedingForm").addEventListener("submit", async function(event) {
    event.preventDefault();

    if (!identifiedPet) {
        alert("Please identify your pet first.");
        return;
    }

    const button = this.querySelector("button[type='submit']");
    const result = document.getElementById("feedingResult");

    const petDetails = {
        animal: identifiedPet.animal,
        breed: identifiedPet.breed,
        name: document.getElementById("petName").value.trim(),
        age: Number(document.getElementById("petAge").value),
        weight: Number(document.getElementById("petWeight").value),
        weight_unit: document.getElementById("weightUnit").value,
        activity: document.getElementById("activityLevel").value,
        body_condition: document.getElementById("bodyCondition").value,
        food_preference: document.getElementById("foodPreference").value,
        allergies: document.getElementById("foodAllergies").value.trim()
    };

    if (!petDetails.name || petDetails.age < 0 || petDetails.weight <= 0) {
        alert("Please enter valid pet details.");
        return;
    }

    button.disabled = true;
    result.textContent = "Preparing your pet's personalised feeding plan...";

    try {
        const response = await fetch("/feeding-plan", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify(petDetails)
        });

        const data = await response.json();

        if (!response.ok || !data.ok) {
            throw new Error(data.message || "Could not generate feeding plan.");
        }

        result.replaceChildren();

        const title = document.createElement("h3");
        title.textContent = `${petDetails.name}'s Personalised Feeding Plan`;
        result.appendChild(title);

        const summary = document.createElement("p");
        summary.textContent = data.plan.summary;
        result.appendChild(summary);

        function addPlanSection(headingText, items) {
            if (!items || !items.length) return;

            const heading = document.createElement("h4");
            heading.textContent = headingText;
            result.appendChild(heading);

            const list = document.createElement("ul");

            items.forEach(item => {
                const li = document.createElement("li");
                li.textContent = item;
                list.appendChild(li);
            });

            result.appendChild(list);
        }

        addPlanSection("Food Recommendations", data.plan.recommendations);
        addPlanSection("Foods to Avoid", data.plan.foods_to_avoid);

        if (data.plan.feeding_frequency) {
            const frequency = document.createElement("p");
            frequency.textContent = "Feeding Frequency: " + data.plan.feeding_frequency;
            result.appendChild(frequency);
        }

        if (data.plan.water) {
            const water = document.createElement("p");
            water.textContent = "Water: " + data.plan.water;
            result.appendChild(water);
        }

        if (data.plan.vet_note) {
            const note = document.createElement("p");
            note.textContent = data.plan.vet_note;
            result.appendChild(note);
        }

    } catch (error) {
        result.textContent = "Error: " + error.message;

    } finally {
        button.disabled = false;
    }
});


// Demo booking
function bookBuddy(name) {
    alert(
        "Demo booking request for " + name +
        ". Booking and payment integration is under development."
    );
}
