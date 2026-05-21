const uploadCard = document.getElementById('uploadCard');
const videoFileInput = document.getElementById('videoFileInput');
const processingCard = document.getElementById('processingCard');
const resultsContainer = document.getElementById('resultsContainer');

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
        handleFiles(files);
    }
}

function handleFileSelect(e) {
    const files = e.target.files;
    if (files.length > 0) {
        handleFiles(files);
    }
}

function handleFiles(fileList) {
    // Convert FileList to array
    const filesArray = Array.from(fileList);
    uploadVideos(filesArray);
}

async function uploadVideos(files) {
    // Show processing UI
    uploadCard.classList.add('hidden');
    processingCard.classList.remove('hidden');

    const formData = new FormData();
    files.forEach(file => {
        formData.append('files', file);
    });

    try {
        const response = await fetch('/api/transcribe', {
            method: 'POST',
            body: formData
        });
        const data = await response.json();
        if (Array.isArray(data)) {
            // Show results
            processingCard.classList.add('hidden');
            renderResults(data);
        } else if (data.error) {
            alert('Error during transcription: ' + data.error);
            resetApp();
        } else {
            // Unexpected shape
            alert('Unexpected response from server');
            resetApp();
        }
    } catch (error) {
        console.error('Error:', error);
        alert('An error occurred while communicating with the server.');
        resetApp();
    }
}

function renderResults(results) {
    resultsContainer.innerHTML = '';
    results.forEach(item => {
        const card = document.createElement('div');
        card.className = 'result-card';
        const header = document.createElement('div');
        header.className = 'result-header';
        const title = document.createElement('h2');
        title.textContent = `Transcription Complete: ${item.filename}`;
        const download = document.createElement('a');
        download.id = `download-${item.filename}`;
        download.className = 'btn btn-success';
        download.href = item.export_url;
        download.download = `${item.filename}.md`;
        download.textContent = 'Export Markdown';
        header.appendChild(title);
        header.appendChild(download);
        const transcriptDiv = document.createElement('div');
        transcriptDiv.className = 'transcript-container';
        const transcriptP = document.createElement('p');
        transcriptP.id = `transcript-${item.filename}`;
        // Preserve line breaks
        transcriptP.innerHTML = item.transcript.split('\n').join('<br><br>');
        transcriptDiv.appendChild(transcriptP);
        const resetBtn = document.createElement('button');
        resetBtn.className = 'btn btn-outline mt-1rem';
        resetBtn.textContent = 'Transcribe Another Video';
        resetBtn.onclick = resetApp;
        card.appendChild(header);
        card.appendChild(transcriptDiv);
        card.appendChild(resetBtn);
        resultsContainer.appendChild(card);
    });
}

function resetApp() {
    videoFileInput.value = '';
    resultsContainer.innerHTML = '';
    processingCard.classList.add('hidden');
    uploadCard.classList.remove('hidden');
}
