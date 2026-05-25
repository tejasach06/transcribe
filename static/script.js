const uploadCard = document.getElementById('uploadCard');
const videoFileInput = document.getElementById('videoFileInput');
const selectVideosBtn = document.getElementById('selectVideosBtn');
const concurrencySelect = document.getElementById('concurrencySelect');
const downloadAllBtn = document.getElementById('downloadAllBtn');
const activeJobs = document.getElementById('activeJobs');
const historyJobs = document.getElementById('historyJobs');
const activeEmpty = document.getElementById('activeEmpty');
const historyEmpty = document.getElementById('historyEmpty');
const activeCount = document.getElementById('activeCount');
const historyCount = document.getElementById('historyCount');
const activeSection = document.getElementById('activeSection');
const historySection = document.getElementById('historySection');
const toast = document.getElementById('toast');

const ACTIVE_STATUSES = new Set(['uploading', 'queued', 'transcribing', 'writing_markdown']);
const CSRF_HEADER = 'X-CSRF-Token';
let pollTimer = null;
let csrfToken = null;

['dragenter', 'dragover', 'dragleave', 'drop'].forEach(eventName => {
    uploadCard.addEventListener(eventName, preventDefaults, false);
});

['dragenter', 'dragover'].forEach(eventName => {
    uploadCard.addEventListener(eventName, () => uploadCard.classList.add('dragover'), false);
});

['dragleave', 'drop'].forEach(eventName => {
    uploadCard.addEventListener(eventName, () => uploadCard.classList.remove('dragover'), false);
});

uploadCard.addEventListener('drop', handleDrop, false);
videoFileInput.addEventListener('change', handleFileSelect, false);
selectVideosBtn.addEventListener('click', () => videoFileInput.click());
concurrencySelect.addEventListener('change', updateConcurrency);

document.querySelectorAll('.tab').forEach(tab => {
    tab.addEventListener('click', () => switchView(tab.dataset.view));
});

function preventDefaults(event) {
    event.preventDefault();
    event.stopPropagation();
}

function handleDrop(event) {
    handleFiles(event.dataTransfer.files);
}

function handleFileSelect(event) {
    handleFiles(event.target.files);
}

function handleFiles(fileList) {
    const files = Array.from(fileList);
    if (!files.length) {
        return;
    }
    uploadVideos(files);
    videoFileInput.value = '';
}

async function uploadVideos(files) {
    renderLocalUploadingRows(files);
    const formData = new FormData();
    files.forEach(file => formData.append('files', file));

    try {
        const response = await apiFetch('/api/jobs', {
            method: 'POST',
            body: formData
        });
        if (!response.ok) {
            throw new Error(await response.text());
        }
        await refreshJobs();
        showToast(`${files.length} video${files.length === 1 ? '' : 's'} queued`);
    } catch (error) {
        console.error(error);
        showToast('Upload failed. Please try again.');
        await refreshJobs();
    }
}

function renderLocalUploadingRows(files) {
    const localJobs = files.map(file => ({
        id: `local-${crypto.randomUUID()}`,
        filename: file.name,
        status: 'uploading',
        progress: 5,
        error: null,
        download_url: null
    }));
    renderJobs(localJobs, []);
    switchView('active');
}

async function loadSession() {
    const response = await fetch('/api/session');
    if (!response.ok) {
        throw new Error(await response.text());
    }
    const data = await response.json();
    captureCsrfToken(response, data);
    return data;
}

async function apiFetch(url, options = {}) {
    const method = (options.method || 'GET').toUpperCase();
    const unsafeMethod = !['GET', 'HEAD', 'OPTIONS', 'TRACE'].includes(method);
    const headers = new Headers(options.headers || {});

    if (unsafeMethod) {
        if (!csrfToken) {
            await loadSession();
        }
        headers.set(CSRF_HEADER, csrfToken);
    }

    const response = await fetch(url, { ...options, headers });
    captureCsrfToken(response);
    return response;
}

function captureCsrfToken(response, data = null) {
    const headerToken = response.headers.get(CSRF_HEADER);
    const bodyToken = data && data.csrf_token;
    if (headerToken || bodyToken) {
        csrfToken = headerToken || bodyToken;
    }
}

async function loadSettings() {
    const response = await apiFetch('/api/settings/concurrency');
    if (!response.ok) {
        return;
    }
    const data = await response.json();
    concurrencySelect.value = String(data.concurrency_limit);
}

async function updateConcurrency() {
    const value = Number(concurrencySelect.value);
    try {
        const response = await apiFetch('/api/settings/concurrency', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ concurrency_limit: value })
        });
        if (!response.ok) {
            throw new Error(await response.text());
        }
        const data = await response.json();
        concurrencySelect.value = String(data.concurrency_limit);
        showToast(`Concurrency set to ${data.concurrency_limit}`);
    } catch (error) {
        console.error(error);
        showToast('Could not update concurrency.');
        await loadSettings();
    }
}

async function refreshJobs() {
    try {
        const response = await apiFetch('/api/jobs');
        if (!response.ok) {
            throw new Error(await response.text());
        }
        const data = await response.json();
        const jobs = data.jobs || [];
        const active = jobs;
        const history = jobs.filter(job => !ACTIVE_STATUSES.has(job.status));
        renderJobs(active, history);
    } catch (error) {
        console.error(error);
        showToast('Could not refresh jobs.');
    }
}

function renderJobs(active, history) {
    activeJobs.innerHTML = '';
    historyJobs.innerHTML = '';

    active.forEach(job => activeJobs.appendChild(createJobRow(job)));
    history.forEach(job => historyJobs.appendChild(createJobRow(job)));

    activeEmpty.classList.toggle('hidden', active.length > 0);
    historyEmpty.classList.toggle('hidden', history.length > 0);
    activeCount.textContent = jobCountText(active.length);
    historyCount.textContent = jobCountText(history.length);

    const hasDownloads = history.some(job => job.status === 'completed' && job.download_url);
    downloadAllBtn.classList.toggle('disabled', !hasDownloads);
    downloadAllBtn.setAttribute('aria-disabled', String(!hasDownloads));
}

function createJobRow(job) {
    const row = document.createElement('article');
    row.className = `job-row status-${job.status}`;
    row.dataset.jobId = job.id;

    const meta = document.createElement('div');
    meta.className = 'job-meta';

    const title = document.createElement('h3');
    title.textContent = job.filename;

    const detail = document.createElement('p');
    detail.textContent = statusText(job);

    meta.appendChild(title);
    meta.appendChild(detail);

    const progress = document.createElement('div');
    progress.className = 'progress';
    progress.setAttribute('aria-label', `${job.progress}% ${job.status}`);
    const bar = document.createElement('span');
    bar.style.width = `${Math.max(0, Math.min(100, job.progress || 0))}%`;
    progress.appendChild(bar);

    const actions = document.createElement('div');
    actions.className = 'job-actions';

    if (job.status === 'completed' && job.download_url) {
        const download = document.createElement('a');
        download.className = 'btn btn-success btn-sm';
        download.href = job.download_url;
        download.textContent = 'Download';
        actions.appendChild(download);
    }

    if (!job.id.startsWith('local-')) {
        const remove = document.createElement('button');
        remove.className = 'btn btn-outline btn-sm';
        remove.type = 'button';
        remove.textContent = 'Delete';
        remove.addEventListener('click', () => deleteJob(job.id));
        actions.appendChild(remove);
    }

    row.appendChild(meta);
    row.appendChild(progress);
    row.appendChild(actions);
    return row;
}

function statusText(job) {
    if (job.status === 'failed') {
        return `Failed${job.error ? `: ${job.error}` : ''}`;
    }
    const labels = {
        uploading: 'Uploading and storing video',
        queued: 'Queued for transcription',
        transcribing: 'Transcribing audio',
        writing_markdown: 'Writing markdown',
        completed: 'Markdown ready'
    };
    return `${labels[job.status] || job.status} · ${job.progress || 0}%`;
}

async function deleteJob(jobId) {
    try {
        const response = await apiFetch(`/api/jobs/${jobId}`, { method: 'DELETE' });
        if (!response.ok) {
            throw new Error(await response.text());
        }
        await refreshJobs();
        showToast('Job deleted');
    } catch (error) {
        console.error(error);
        showToast('Could not delete job.');
    }
}

function switchView(view) {
    const showHistory = view === 'history';
    activeSection.classList.toggle('hidden', showHistory);
    historySection.classList.toggle('hidden', !showHistory);
    document.querySelectorAll('.tab').forEach(tab => {
        tab.classList.toggle('active', tab.dataset.view === view);
    });
    const nextPath = showHistory ? '/history' : '/';
    if (window.location.pathname !== nextPath) {
        window.history.pushState({}, '', nextPath);
    }
}

function jobCountText(count) {
    return `${count} job${count === 1 ? '' : 's'}`;
}

function showToast(message) {
    toast.textContent = message;
    toast.classList.remove('hidden');
    window.clearTimeout(showToast.timeoutId);
    showToast.timeoutId = window.setTimeout(() => {
        toast.classList.add('hidden');
    }, 2600);
}

async function boot() {
    await loadSession();
    await loadSettings();
    await refreshJobs();
    switchView(window.location.pathname === '/history' ? 'history' : 'active');
    pollTimer = window.setInterval(refreshJobs, 2000);
}

window.addEventListener('popstate', () => {
    switchView(window.location.pathname === '/history' ? 'history' : 'active');
});

window.addEventListener('beforeunload', () => {
    if (pollTimer) {
        window.clearInterval(pollTimer);
    }
});

boot();
