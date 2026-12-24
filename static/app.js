
// SMARTRECOVER - JAVASCRIPT

document.addEventListener("DOMContentLoaded", function () {

    // Image preview before uploading
    const imageInput = document.querySelector('input[type="file"]');

    if (imageInput) {
        const preview = document.createElement("img");

        preview.style.maxWidth = "200px";
        preview.style.maxHeight = "200px";
        preview.style.display = "none";
        preview.style.marginTop = "15px";
        preview.style.borderRadius = "10px";
        preview.style.objectFit = "cover";

        imageInput.parentElement.appendChild(preview);

        imageInput.addEventListener("change", function () {

            const file = this.files[0];

            if (file) {
                if (!file.type.startsWith("image/")) {
                    alert("Please select a valid image file.");
                    this.value = "";
                    preview.style.display = "none";
                    return;
                }

                preview.src = URL.createObjectURL(file);
                preview.style.display = "block";
            } else {
                preview.style.display = "none";
            }
        });
    }

});
