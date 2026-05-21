const uploadCard = document.getElementById('uploadCard');
const videoFileInput = document.getElementById('videoFileInput');
const processingCard = document.getElementById('processingCard');
const resultCard = document.getElementById('resultCard');
const transcriptText = document.getElementById('transcriptText');
const downloadBtn = document.getElementById('downloadBtn');

// Drag and drop events
['dragenter', 'dragover', 'dragleave', 'drop'].forEach(eventName => {
    uploadCard.addEventListener(eventName, preventDefaults, false);
});

function preventDefaults(e) {
    e.preventDefault();
    e.stopPropagation();
}

['dragenter', 'dragover'].forEach(eventName => {
    uploadCard.addEventListener(eventName, () => uploadCard.classList.add('dragover'), false);
});

['dragleave', 'drop'].forEach(eventName => {
    uploadCard.addEventListener(eventName, () => uploadCard.classList.remove('dragover'), false);
});

uploadCard.addEventListener('drop', handleDrop, false);
videoFileInput.addEventListener('change', handleFileSelect, false);

function handleDrop(e) {
    const dt = e.dataTransfer;
    const files = dt.files;
    
    if (files.length > 0) {
        handleFile(files[0]);
    }
}

function handleFileSelect(e) {
    const files = e.target.files;
    if (files.length > 0) {
        handleFile(files[0]);
    }
}

function handleFile(file) {
    // Check if it's a video file
    if (!file.type.startsWith('video/')) {
        alert('Please upload a valid video file.');
        return;
    }

    uploadVideo(file);
}

async function uploadVideo(file) {
    // Show processing UI
    uploadCard.classList.add('hidden');
    processingCard.classList.remove('hidden');

    const formData = new FormData();
    formData.append('file', file);

    try {
        const response = await fetch('/api/transcribe', {
            method: 'POST',
            body: formData
        });

        const data = await response.json();

        if (data.error) {
            alert('Error during transcription: ' + data.error);
            resetApp();
            return;
        }

        // Show results
        processingCard.classList.add('hidden');
        resultCard.classList.remove('hidden');
        
        // Format text with paragraphs
        const formattedText = data.transcript.split('\n').join('<br><br>');
        transcriptText.innerHTML = formattedText;
        
        // Setup download link
        downloadBtn.href = data.export_url;
        downloadBtn.download = data.filename + '.md';

    } catch (error) {
        console.error('Error:', error);
        alert('An error occurred while communicating with the server.');
        resetApp();
    }
}

function resetApp() {
    videoFileInput.value = '';
    resultCard.classList.add('hidden');
    processingCard.classList.add('hidden');
    uploadCard.classList.remove('hidden');
    transcriptText.innerHTML = '';
}
