/**
 * DocGuard — Client-Side JavaScript
 * ==================================
 * Handles file upload, scan submission, results rendering,
 * side-by-side comparison, dark mode, and export.
 */

// ── State ──
let uploadedFiles = [];
let currentResults = null;
let scanId = null;

// ── DOM Ready ──
document.addEventListener('DOMContentLoaded', () => {
    initUploadZone();
    initThemeToggle();
    initSliders();
});

// ====================================================================
// THEME TOGGLE
// ====================================================================

function initThemeToggle() {
    const toggle = document.getElementById('themeToggle');
    if (!toggle) return;

    const saved = localStorage.getItem('theme');
    if (saved === 'dark') {
        document.documentElement.setAttribute('data-theme', 'dark');
        toggle.textContent = '☀️';
    }

    toggle.addEventListener('click', () => {
        const current = document.documentElement.getAttribute('data-theme');
        if (current === 'dark') {
            document.documentElement.removeAttribute('data-theme');
            toggle.textContent = '🌙';
            localStorage.setItem('theme', 'light');
        } else {
            document.documentElement.setAttribute('data-theme', 'dark');
            toggle.textContent = '☀️';
            localStorage.setItem('theme', 'dark');
        }
    });
}

// ====================================================================
// SLIDER CONTROLS
// ====================================================================

function initSliders() {
    const thresholdSlider = document.getElementById('threshold');
    const thresholdLabel = document.getElementById('thresholdLabel');

    if (thresholdSlider && thresholdLabel) {
        thresholdSlider.addEventListener('input', () => {
            const val = parseFloat(thresholdSlider.value);
            if (val <= 0.15) thresholdLabel.textContent = 'Very Relaxed';
            else if (val <= 0.30) thresholdLabel.textContent = 'Balanced';
            else if (val <= 0.50) thresholdLabel.textContent = 'Moderate';
            else if (val <= 0.70) thresholdLabel.textContent = 'Strict';
            else thresholdLabel.textContent = 'Very Strict';
        });
    }
}

// ====================================================================
// FILE UPLOAD
// ====================================================================

function initUploadZone() {
    const zone = document.getElementById('uploadZone');
    const fileInput = document.getElementById('fileInput');
    if (!zone || !fileInput) return;

    zone.addEventListener('click', (e) => {
        if (e.target.closest('.remove-file')) return;
        fileInput.click();
    });

    fileInput.addEventListener('change', () => {
        addFiles(fileInput.files);
        fileInput.value = '';
    });

    zone.addEventListener('dragover', (e) => {
        e.preventDefault();
        zone.classList.add('dragover');
    });

    zone.addEventListener('dragleave', () => {
        zone.classList.remove('dragover');
    });

    zone.addEventListener('drop', (e) => {
        e.preventDefault();
        zone.classList.remove('dragover');
        addFiles(e.dataTransfer.files);
    });
}

function addFiles(fileList) {
    const validExts = ['.txt', '.docx', '.pdf'];

    for (const file of fileList) {
        const ext = '.' + file.name.split('.').pop().toLowerCase();
        if (!validExts.includes(ext)) {
            showToast(`Unsupported file type: ${file.name}. Use .txt, .docx, or .pdf`, 'error');
            continue;
        }

        if (uploadedFiles.some(f => f.name === file.name && f.size === file.size)) {
            continue;
        }

        uploadedFiles.push(file);
    }

    renderFileList();
    updateScanButton();
}

function removeFile(index) {
    uploadedFiles.splice(index, 1);
    renderFileList();
    updateScanButton();
}

function renderFileList() {
    const container = document.getElementById('fileList');
    if (!container) return;

    if (uploadedFiles.length === 0) {
        container.innerHTML = '';
        return;
    }

    container.innerHTML = uploadedFiles.map((file, idx) => {
        const ext = file.name.split('.').pop().toLowerCase();
        const size = formatFileSize(file.size);
        return `
            <div class="file-chip">
                <span class="file-ext file-ext-${ext}">${ext}</span>
                <span>${file.name}</span>
                <span class="text-muted">(${size})</span>
                <button class="remove-file" onclick="event.stopPropagation(); removeFile(${idx})" title="Remove">✕</button>
            </div>
        `;
    }).join('');
}

function updateScanButton() {
    const btn = document.getElementById('scanBtn');
    if (btn) {
        btn.disabled = uploadedFiles.length < 2;
    }
}

function formatFileSize(bytes) {
    if (bytes < 1024) return bytes + ' B';
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
    return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
}

// ====================================================================
// SCAN SUBMISSION
// ====================================================================

async function startScan() {
    if (uploadedFiles.length < 2) {
        showToast('Please upload at least 2 files to compare.', 'error');
        return;
    }

    const threshold = document.getElementById('threshold')?.value || 0.3;
    const k = document.getElementById('shingleSize')?.value || 5;

    const formData = new FormData();
    formData.append('threshold', threshold);
    formData.append('k', k);

    for (const file of uploadedFiles) {
        formData.append('files', file);
    }

    const progressContainer = document.getElementById('progressContainer');
    const progressFill = document.getElementById('progressFill');
    const progressText = document.getElementById('progressText');
    const scanBtn = document.getElementById('scanBtn');
    const spinner = document.getElementById('scanSpinner');

    progressContainer.classList.add('active');
    scanBtn.disabled = true;
    if (spinner) spinner.style.display = 'inline-block';

    let progress = 0;
    const progressInterval = setInterval(() => {
        progress = Math.min(progress + Math.random() * 15, 90);
        progressFill.style.width = progress + '%';
        progressText.textContent = getProgressMessage(progress);
    }, 400);

    try {
        const response = await fetch('/scan', {
            method: 'POST',
            body: formData
        });

        clearInterval(progressInterval);
        progressFill.style.width = '100%';
        progressText.textContent = '✅ Done! Preparing your results...';

        const data = await response.json();

        if (data.error) {
            showToast(data.error, 'error');
            progressContainer.classList.remove('active');
            scanBtn.disabled = false;
            if (spinner) spinner.style.display = 'none';
            return;
        }

        currentResults = data;
        scanId = data.scan_id;

        setTimeout(() => {
            progressContainer.classList.remove('active');
            scanBtn.disabled = false;
            if (spinner) spinner.style.display = 'none';
            renderResults(data);
            showToast(`Check complete! ${data.summary.flagged_pairs} suspicious pair${data.summary.flagged_pairs !== 1 ? 's' : ''} found.`, 
                       data.summary.flagged_pairs > 0 ? 'warning' : 'success');
        }, 500);

    } catch (err) {
        clearInterval(progressInterval);
        progressContainer.classList.remove('active');
        scanBtn.disabled = false;
        if (spinner) spinner.style.display = 'none';
        showToast('Something went wrong: ' + err.message, 'error');
    }
}

function getProgressMessage(progress) {
    if (progress < 15) return '📄 Reading your files...';
    if (progress < 30) return '🔗 Breaking text into chunks...';
    if (progress < 45) return '🔐 Creating document fingerprints...';
    if (progress < 60) return '📊 Finding similar documents...';
    if (progress < 75) return '🔍 Looking for copied passages...';
    if (progress < 85) return '📐 Measuring content similarity...';
    return '✨ Almost done...';
}

// ====================================================================
// RESULTS RENDERING
// ====================================================================

function renderResults(data) {
    const section = document.getElementById('resultsSection');
    if (!section) return;

    section.classList.add('active');
    section.scrollIntoView({ behavior: 'smooth', block: 'start' });

    document.getElementById('totalDocs').textContent = data.summary.total_documents;
    document.getElementById('pairsChecked').textContent = data.summary.total_pairs_checked;
    document.getElementById('flaggedPairs').textContent = data.summary.flagged_pairs;
    document.getElementById('scanTime').textContent = data.summary.scan_time + 's';

    renderResultsTable(data.all_results);
}

function renderResultsTable(results) {
    const tbody = document.getElementById('resultsTableBody');
    if (!tbody) return;

    if (results.length === 0) {
        tbody.innerHTML = `
            <tr>
                <td colspan="7" class="no-results">
                    <div class="no-results-icon">✅</div>
                    <p>No document pairs to compare.</p>
                </td>
            </tr>
        `;
        return;
    }

    tbody.innerHTML = results.map((result, idx) => {
        const sim = result.overall_similarity;
        const simClass = sim >= 0.7 ? 'sim-high' : sim >= 0.3 ? 'sim-medium' : 'sim-low';
        const simIcon = sim >= 0.7 ? '🔴' : sim >= 0.3 ? '🟡' : '🟢';
        const matchCount = result.exact_matches ? result.exact_matches.length : 0;

        return `
            <tr>
                <td><strong>${result.doc1}</strong></td>
                <td><strong>${result.doc2}</strong></td>
                <td><span class="sim-badge ${simClass}">${simIcon} ${(sim * 100).toFixed(1)}%</span></td>
                <td class="font-mono">${(result.jaccard_similarity * 100).toFixed(1)}%</td>
                <td class="font-mono">${(result.cosine_similarity * 100).toFixed(1)}%</td>
                <td>${matchCount}</td>
                <td>
                    <button class="compare-btn" onclick="showComparison(${idx})">
                        Compare ➔
                    </button>
                </td>
            </tr>
        `;
    }).join('');
}

// ====================================================================
// SIDE-BY-SIDE COMPARISON
// ====================================================================

function showComparison(index) {
    if (!currentResults || !currentResults.all_results[index]) return;

    const result = currentResults.all_results[index];
    const modal = document.getElementById('comparisonModal');
    if (!modal) return;

    document.getElementById('compDoc1Name').textContent = result.doc1;
    document.getElementById('compDoc2Name').textContent = result.doc2;
    document.getElementById('compOverall').textContent = (result.overall_similarity * 100).toFixed(1) + '%';
    document.getElementById('compJaccard').textContent = (result.jaccard_similarity * 100).toFixed(1) + '%';
    document.getElementById('compCosine').textContent = (result.cosine_similarity * 100).toFixed(1) + '%';

    const doc1Content = document.getElementById('doc1Content');
    const doc2Content = document.getElementById('doc2Content');

    doc1Content.innerHTML = result.highlights?.doc1 || '<em>No content available</em>';
    doc2Content.innerHTML = result.highlights?.doc2 || '<em>No content available</em>';

    renderMatchesList(result.exact_matches || []);

    modal.style.display = 'block';
    modal.scrollIntoView({ behavior: 'smooth', block: 'start' });

    initSyncScroll(doc1Content, doc2Content);
}

function closeComparison() {
    const modal = document.getElementById('comparisonModal');
    if (modal) {
        modal.style.display = 'none';
    }
}

function renderMatchesList(matches) {
    const container = document.getElementById('matchesList');
    if (!container) return;

    if (matches.length === 0) {
        container.innerHTML = `
            <div class="empty-state">
                <div class="empty-icon">✅</div>
                <h3>No Exact Copies Found</h3>
                <p>These documents don't share any word-for-word copied sections.</p>
            </div>
        `;
        return;
    }

    container.innerHTML = matches.map((match, idx) => `
        <div class="match-card">
            <div class="match-meta">
                <span>Match #${idx + 1}</span>
                <span>${match.length} words long</span>
                <span>Found at word ${match.word_pos1} in File 1</span>
                <span>Found at word ${match.word_pos2} in File 2</span>
            </div>
            <div class="match-text">"${escapeHtml(match.text)}"</div>
        </div>
    `).join('');
}

function initSyncScroll(panel1, panel2) {
    let isSyncing = false;

    panel1.addEventListener('scroll', () => {
        if (isSyncing) return;
        isSyncing = true;
        const ratio = panel1.scrollTop / (panel1.scrollHeight - panel1.clientHeight || 1);
        panel2.scrollTop = ratio * (panel2.scrollHeight - panel2.clientHeight);
        isSyncing = false;
    });

    panel2.addEventListener('scroll', () => {
        if (isSyncing) return;
        isSyncing = true;
        const ratio = panel2.scrollTop / (panel2.scrollHeight - panel2.clientHeight || 1);
        panel1.scrollTop = ratio * (panel1.scrollHeight - panel1.clientHeight);
        isSyncing = false;
    });
}

// ====================================================================
// EXPORT
// ====================================================================

function exportResults() {
    if (!currentResults) {
        showToast('No results to download.', 'error');
        return;
    }

    const exportData = {
        scan_id: scanId,
        timestamp: new Date().toISOString(),
        summary: currentResults.summary,
        results: currentResults.all_results.map(r => ({
            file1: r.doc1,
            file2: r.doc2,
            similarity_score: r.overall_similarity,
            text_overlap: r.jaccard_similarity,
            content_match: r.cosine_similarity,
            match_coverage: r.match_coverage,
            copied_passages: r.exact_matches
        }))
    };

    const blob = new Blob([JSON.stringify(exportData, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `docguard_report_${scanId || 'results'}.json`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);

    showToast('Report downloaded!', 'success');
}

// ====================================================================
// TOAST NOTIFICATIONS
// ====================================================================

function showToast(message, type = 'success') {
    let container = document.getElementById('toastContainer');
    if (!container) {
        container = document.createElement('div');
        container.id = 'toastContainer';
        container.className = 'toast-container';
        document.body.appendChild(container);
    }

    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    
    const icons = { success: '✅', error: '❌', warning: '⚠️' };
    toast.innerHTML = `<span>${icons[type] || ''}</span> ${escapeHtml(message)}`;

    container.appendChild(toast);

    setTimeout(() => {
        toast.remove();
    }, 4000);
}

// ====================================================================
// UTILITIES
// ====================================================================

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}
