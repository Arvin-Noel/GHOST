// ══════════════════════════════════════════════════
// DHI ERP — Student Portal JS
// ══════════════════════════════════════════════════
const API = '';
let currentUser = null;

// ─── Boot — check session ───
(async () => {
    try {
        const res = await fetch(`${API}/api/auth/me`, { credentials: 'include' });
        if (res.ok) {
            const data = await res.json();
            if (data.role === 'student') {
                currentUser = data;
                enterApp();
                return;
            }
        }
    } catch (e) { }
    // Not logged in — show login screen (already visible by default)
})();

// ─── Screen switching (login ↔ register) ───
function showScreen(screen) {
    document.getElementById('login-screen').style.display = screen === 'login' ? '' : 'none';
    document.getElementById('register-screen').style.display = screen === 'register' ? '' : 'none';
    document.getElementById('app-wrapper').style.display = screen === 'app' ? '' : 'none';
}

// ─── Login ───
async function doLogin() {
    const identifier = document.getElementById('login-email').value.trim();
    const password = document.getElementById('login-password').value;
    const errEl = document.getElementById('login-error');
    errEl.style.display = 'none';

    if (!identifier || !password) { showErr(errEl, 'Please enter your USN/email and password'); return; }

    try {
        const res = await fetch(`${API}/api/auth/login`, {
            method: 'POST', credentials: 'include',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ identifier, password })
        });
        const data = await res.json();
        if (!res.ok) { showErr(errEl, data.error || 'Login failed'); return; }
        if (data.role !== 'student') { showErr(errEl, 'This portal is for students only.'); return; }
        currentUser = data;
        enterApp();
    } catch (e) { showErr(errEl, 'Network error — try again'); }
}

// Allow enter key on login fields
document.getElementById('login-password')?.addEventListener('keydown', e => { if (e.key === 'Enter') doLogin(); });
document.getElementById('login-email')?.addEventListener('keydown', e => { if (e.key === 'Enter') doLogin(); });

// ─── Registration ───
async function doRegister() {
    const name = document.getElementById('reg-name').value.trim();
    const email = document.getElementById('reg-email').value.trim();
    const usrUsn = document.getElementById('reg-usn').value.trim().toUpperCase();
    const semester = document.getElementById('reg-semester').value;
    const password = document.getElementById('reg-password').value;
    const confirm = document.getElementById('reg-confirm-password').value;
    const errEl = document.getElementById('reg-error');
    const okEl = document.getElementById('reg-success');
    errEl.style.display = 'none';
    okEl.style.display = 'none';

    if (!name || !email || !usrUsn || !semester || !password) {
        showErr(errEl, 'All fields are required'); return;
    }
    if (password.length < 6) { showErr(errEl, 'Password must be at least 6 characters'); return; }
    if (password !== confirm) { showErr(errEl, 'Passwords do not match'); return; }

    try {
        const res = await fetch(`${API}/api/auth/register`, {
            method: 'POST', credentials: 'include',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name, email, usn: usrUsn, semester, password })
        });
        const data = await res.json();
        if (!res.ok) { showErr(errEl, data.error || 'Registration failed'); return; }

        // Show USN prominently
        const usn = data.usn || '';
        okEl.innerHTML = `
          <div style="text-align:center;padding:.5rem 0">
            <div style="font-size:1rem;font-weight:600;color:var(--success);margin-bottom:.4rem">✅ Account created successfully!</div>
            <div style="background:var(--primary);border-radius:8px;padding:.8rem 1.2rem;display:inline-block;margin:.4rem 0">
              <div style="font-size:.75rem;color:#94a3b8;letter-spacing:.08em;text-transform:uppercase">Your USN</div>
              <div style="font-size:1.6rem;font-weight:700;color:#fff;letter-spacing:.15em;font-family:monospace">${escHtml(usn)}</div>
            </div>
            <div style="font-size:.8rem;color:var(--text-muted);margin-top:.4rem">
              <i class="fa fa-envelope"></i> USN sent to your email. Use it to log in.<br>
              <small>Redirecting to login in <span id="redir-countdown">5</span>s…</small>
            </div>
          </div>`;
        okEl.style.display = 'block';

        // Clear form
        ['reg-name', 'reg-email', 'reg-campus-code', 'reg-semester', 'reg-password', 'reg-confirm-password'].forEach(
            id => { const el = document.getElementById(id); if (el) el.value = ''; }
        );
        document.getElementById('campus-code-status').innerHTML = '';

        // Auto-redirect to login with prefilled USN after 5s
        let secs = 5;
        const timer = setInterval(() => {
            secs--;
            const cd = document.getElementById('redir-countdown');
            if (cd) cd.textContent = secs;
            if (secs <= 0) {
                clearInterval(timer);
                document.getElementById('login-email').value = usn;
                showScreen('login');
            }
        }, 1000);
    } catch (e) { showErr(errEl, 'Network error — try again'); }
}

// Validate campus code on blur
document.getElementById('reg-campus-code')?.addEventListener('blur', async function () {
    const code = this.value.trim().toUpperCase();
    const el = document.getElementById('campus-code-status');
    if (!code) { el.innerHTML = ''; return; }
    try {
        const res = await fetch(`${API}/api/validate-campus-code`, {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ code })
        });
        const data = await res.json();
        if (data.valid) {
            el.innerHTML = `<span class="field-ok">✓ ${data.campus_name} — ${data.department_name} (${data.batch_year || ''})</span>`;
        } else {
            el.innerHTML = `<span class="field-error">✗ Invalid campus code</span>`;
        }
    } catch (e) { el.innerHTML = ''; }
});

// ─── Enter App ───
function enterApp() {
    showScreen('app');
    renderUserInfo();
    loadNotices();
}

function renderUserInfo() {
    document.getElementById('st-name').textContent = currentUser.name;
    document.getElementById('st-usn').textContent = `USN: ${currentUser.usn || '—'}`;
    document.getElementById('st-semester').textContent = `Sem: ${currentUser.semester || '—'}`;
    document.getElementById('welcome-name').textContent = currentUser.name;
}

// ─── Navigation ───
document.querySelectorAll('.nav-item').forEach(item => {
    item.addEventListener('click', e => {
        e.preventDefault();
        const target = item.dataset.target;
        if (!target) return;
        document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
        item.classList.add('active');
        document.querySelectorAll('.content-section').forEach(s => s.classList.remove('active'));
        const sec = document.getElementById(`sec-${target}`);
        if (sec) sec.classList.add('active');
        document.getElementById('page-title').textContent =
            {
                dashboard: 'Dashboard', attendance: 'Attendance', assignments: 'Assignments',
                academics: 'Results & Exams', fees: 'Fee Payments', profile: 'Profile'
            }[target] || target;
        // Load data on tab switch
        if (target === 'dashboard') loadNotices();
        if (target === 'attendance') loadAttendance();
        if (target === 'assignments') loadAssignments();
        if (target === 'academics') { loadResults(); loadExams(); }
        if (target === 'fees') loadFees();
        if (target === 'profile') loadProfile();
    });
});

// ─── Notices (same format as faculty/admin) ───
async function loadNotices() {
    const container = document.getElementById('notice-list');
    try {
        const res = await fetch(`${API}/api/student/notices`, { credentials: 'include' });
        if (!res.ok) throw new Error();
        const notices = await res.json();
        if (!notices.length) {
            container.innerHTML = '<p class="text-muted">No notices available.</p>';
            return;
        }
        const now = new Date();
        container.innerHTML = notices.map(n => {
            const posted = new Date(n.posted_at);
            const isNew = (now - posted) < 48 * 3600 * 1000; // 48 hours
            return `
      <div class="notice-item ${n.is_urgent ? 'urgent' : ''} ${n.notice_type === 'circular' ? 'circular' : ''}">
        <h4>
          ${n.is_urgent ? '<span class="badge badge-danger" style="margin-right:.4rem;font-size:.68rem;">🔴 URGENT</span>' : ''}
          ${n.notice_type === 'circular' ? '<span class="badge badge-info" style="margin-right:.4rem;font-size:.68rem;">📋 Circular</span>' : ''}
          ${isNew ? '<span class="badge badge-success" style="margin-right:.4rem;font-size:.68rem;">NEW</span>' : ''}
          ${escHtml(n.title)}
        </h4>
        <p>${escHtml(n.content)}</p>
        <div class="notice-meta">
          <i class="fa fa-user-circle"></i> ${escHtml(n.posted_by_name)} · <i class="fa fa-clock"></i> ${relTime(n.posted_at)}
          ${n.audience !== 'all' ? ` · <span class="badge badge-info" style="font-size:.62rem">${n.audience}</span>` : ''}
        </div>
      </div>`;
        }).join('');
    } catch (e) {
        container.innerHTML = '<p class="text-muted">Failed to load notices.</p>';
    }
}

// ─── Attendance ───
async function loadAttendance() {
    const tbody = document.getElementById('attendance-tbody');
    try {
        const res = await fetch(`${API}/api/student/attendance`, { credentials: 'include' });
        if (!res.ok) throw new Error();
        const data = await res.json();
        if (!data.length) { tbody.innerHTML = emptyRow(5, 'No attendance records'); return; }
        tbody.innerHTML = data.map(a => {
            const pct = a.percentage;
            const cls = pct >= 75 ? 'badge-success' : pct >= 65 ? 'badge-warning' : 'badge-danger';
            const lbl = pct >= 75 ? 'Safe' : pct >= 65 ? 'Warning' : 'Shortage';
            return `<tr>
        <td><strong>${escHtml(a.subject)}</strong></td>
        <td>${a.total}</td>
        <td>${a.present}</td>
        <td><strong>${pct}%</strong></td>
        <td><span class="badge ${cls}">${lbl}</span></td>
      </tr>`;
        }).join('');
    } catch (e) { tbody.innerHTML = emptyRow(5, 'Error loading attendance'); }
}

// ─── Assignments ───
async function loadAssignments() {
    const grid = document.getElementById('assignment-grid');
    try {
        const res = await fetch(`${API}/api/student/assignments`, { credentials: 'include' });
        if (!res.ok) throw new Error();
        const data = await res.json();
        if (!data.length) { grid.innerHTML = '<p class="text-muted" style="padding:1rem">No assignments posted yet.</p>'; return; }
        grid.innerHTML = data.map(a => `
      <div class="assign-card">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:.3rem">
          <span class="badge badge-info">${escHtml(a.subject)}</span>
          ${a.due_date ? `<span style="font-size:.78rem;color:var(--warning);font-weight:600">Due: ${a.due_date}</span>` : ''}
        </div>
        <h4>${escHtml(a.title)}</h4>
        <p>${escHtml(a.description || 'No description')}</p>
        <div style="display:flex;align-items:center;gap:.6rem;margin-top:.5rem">
          <span style="font-size:.78rem;color:var(--text-muted)">By ${escHtml(a.faculty_name)}</span>
          <span style="flex:1"></span>
          ${a.submitted
                ? `<span class="badge ${a.submission_status === 'approved' ? 'badge-success' : a.submission_status === 'rejected' ? 'badge-danger' : 'badge-warning'}">${a.submission_status}</span>`
                : `<button class="btn btn-primary btn-sm" onclick="openUpload(${a.id},'${escAttr(a.title)}')"><i class="fa fa-upload"></i> Submit</button>`}
        </div>
      </div>
    `).join('');
    } catch (e) { grid.innerHTML = '<p class="text-muted" style="padding:1rem">Error loading assignments.</p>'; }
}

function openUpload(assignId, title) {
    document.getElementById('modal-assignment-id').value = assignId;
    document.getElementById('upload-title').value = title + ' — Submission';
    document.getElementById('upload-desc').value = '';
    document.getElementById('upload-file').value = '';
    openModal('upload-modal');
}

document.getElementById('upload-form').addEventListener('submit', async e => {
    e.preventDefault();
    const assignId = document.getElementById('modal-assignment-id').value;
    const title = document.getElementById('upload-title').value.trim();
    const desc = document.getElementById('upload-desc').value.trim();
    const file = document.getElementById('upload-file').files[0];
    if (!file) return alert('Select a file');
    const fd = new FormData();
    fd.append('title', title); fd.append('description', desc); fd.append('file', file);
    if (assignId) fd.append('assignment_id', assignId);
    try {
        const res = await fetch(`${API}/api/student/upload`, { method: 'POST', credentials: 'include', body: fd });
        const data = await res.json();
        if (res.ok) { closeModal('upload-modal'); loadAssignments(); alert('Submitted successfully!'); }
        else { alert(data.error || 'Upload failed'); }
    } catch (e) { alert('Network error'); }
});

// ─── Results ───
async function loadResults() {
    const tbody = document.getElementById('results-tbody');
    try {
        const res = await fetch(`${API}/api/student/results`, { credentials: 'include' });
        if (!res.ok) throw new Error();
        const data = await res.json();
        if (!data.length) { tbody.innerHTML = emptyRow(3, 'No results available'); return; }
        tbody.innerHTML = data.map(r => {
            const gc = r.grade === 'O' ? 'color:#06b6d4' :
                r.grade?.startsWith('A') ? 'color:var(--success)' :
                    r.grade?.startsWith('B') ? 'color:var(--accent)' :
                        r.grade === 'F' ? 'color:var(--danger)' : '';
            return `<tr>
        <td>${escHtml(r.subject)}</td>
        <td>${r.total_marks} / ${r.max_marks}</td>
        <td><strong style="${gc}">${escHtml(r.grade || '—')}</strong></td>
      </tr>`;
        }).join('');
    } catch (e) { tbody.innerHTML = emptyRow(3, 'Error loading results'); }
}

// ─── Exams ───
async function loadExams() {
    const tbody = document.getElementById('exams-tbody');
    try {
        const res = await fetch(`${API}/api/student/exams`, { credentials: 'include' });
        if (!res.ok) throw new Error();
        const data = await res.json();
        if (!data.length) { tbody.innerHTML = emptyRow(3, 'No exam applications'); return; }
        tbody.innerHTML = data.map(a => {
            const cls = a.status === 'approved' ? 'badge-success' : a.status === 'rejected' ? 'badge-danger' : 'badge-warning';
            return `<tr>
        <td><strong>${escHtml(a.exam_type)}</strong> (Sem ${escHtml(a.semester)})</td>
        <td style="font-size:.85rem;color:var(--text-muted)">${relTime(a.applied_at)}</td>
        <td><span class="badge ${cls}">${a.status}</span></td>
      </tr>`;
        }).join('');
    } catch (e) { tbody.innerHTML = emptyRow(3, 'Error loading exams'); }
}

document.getElementById('exam-form').addEventListener('submit', async e => {
    e.preventDefault();
    const exam_type = document.getElementById('exam-type').value;
    const subjectsRaw = document.getElementById('exam-subjects').value;
    const subjects = subjectsRaw.split(',').map(s => s.trim()).filter(Boolean);
    if (!subjects.length) return alert('Enter at least one subject');
    try {
        const res = await fetch(`${API}/api/student/exam/apply`, {
            method: 'POST', credentials: 'include',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ exam_type, subjects, semester: currentUser.semester })
        });
        const data = await res.json();
        if (res.ok) { closeModal('exam-modal'); loadExams(); alert('Exam application submitted!'); }
        else { alert(data.error || 'Failed'); }
    } catch (e) { alert('Network error'); }
});

// ─── Fees ───
async function loadFees() {
    const tbody = document.getElementById('fees-tbody');
    try {
        const res = await fetch(`${API}/api/student/fees`, { credentials: 'include' });
        if (!res.ok) throw new Error();
        const data = await res.json();
        if (!data.length) { tbody.innerHTML = emptyRow(6, 'No fee records'); return; }
        tbody.innerHTML = data.map(f => {
            const cls = f.status === 'paid' ? 'badge-success' : 'badge-warning';
            return `<tr>
        <td><strong>${escHtml(f.fee_type)}</strong></td>
        <td>₹${f.amount.toLocaleString('en-IN')}</td>
        <td>${f.due_date || '—'}</td>
        <td>${f.txn_ref ? `<code style="font-size:.82rem">${f.txn_ref}</code>` : '—'}</td>
        <td><span class="badge ${cls}">${f.status}</span></td>
        <td>
          ${f.status === 'pending'
                    ? `<button class="btn btn-primary btn-sm" onclick="payFee(${f.id})"><i class="fa fa-credit-card"></i> Pay Now</button>`
                    : '<span style="font-size:.8rem;color:var(--success);font-weight:600">✓ Paid</span>'}
        </td>
      </tr>`;
        }).join('');
    } catch (e) { tbody.innerHTML = emptyRow(6, 'Error loading fees'); }
}

async function payFee(feeId) {
    if (!confirm('Proceed with payment?')) return;
    try {
        const res = await fetch(`${API}/api/student/fee/pay/${feeId}`, { method: 'POST', credentials: 'include' });
        const data = await res.json();
        if (res.ok) { alert(`Payment successful! TXN: ${data.txn_ref}`); loadFees(); }
        else { alert(data.error || 'Payment failed'); }
    } catch (e) { alert('Network error'); }
}

// ─── Profile ───
function loadProfile() {
    if (!currentUser) return;
    document.getElementById('profile-name').textContent = currentUser.name || '—';
    document.getElementById('profile-email').textContent = currentUser.email || '—';
    document.getElementById('profile-usn').textContent = currentUser.usn || '—';
    document.getElementById('profile-semester').textContent = currentUser.semester || '—';
    document.getElementById('profile-campus').textContent = currentUser.campus_name || '—';
    document.getElementById('profile-dept').textContent = currentUser.department_name || '—';
    document.getElementById('profile-phone').textContent = currentUser.phone || '—';
    document.getElementById('edit-name').value = currentUser.name || '';
    document.getElementById('edit-phone').value = currentUser.phone || '';
}

async function updateProfile() {
    const name = document.getElementById('edit-name').value.trim();
    const phone = document.getElementById('edit-phone').value.trim();
    try {
        const res = await fetch(`${API}/api/student/profile`, {
            method: 'PATCH', credentials: 'include',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name, phone })
        });
        if (res.ok) {
            currentUser.name = name; currentUser.phone = phone;
            renderUserInfo(); loadProfile();
            closeModal('edit-profile-modal');
            alert('Profile updated!');
        } else { const d = await res.json(); alert(d.error || 'Failed'); }
    } catch (e) { alert('Network error'); }
}

async function changePassword() {
    const old_password = document.getElementById('pwd-old').value;
    const new_password = document.getElementById('pwd-new').value;
    const confirm = document.getElementById('pwd-confirm').value;
    const errEl = document.getElementById('pwd-error');
    const okEl = document.getElementById('pwd-success');
    errEl.style.display = 'none'; okEl.style.display = 'none';

    if (!old_password || !new_password) { showErr(errEl, 'Fill in all fields'); return; }
    if (new_password !== confirm) { showErr(errEl, 'New passwords do not match'); return; }

    try {
        const res = await fetch(`${API}/api/student/change-password`, {
            method: 'POST', credentials: 'include',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ old_password, new_password })
        });
        const data = await res.json();
        if (res.ok) {
            okEl.textContent = '✓ ' + data.message; okEl.style.display = 'block';
            document.getElementById('pwd-old').value = '';
            document.getElementById('pwd-new').value = '';
            document.getElementById('pwd-confirm').value = '';
        } else { showErr(errEl, data.error || 'Failed'); }
    } catch (e) { showErr(errEl, 'Network error'); }
}

// ─── Logout ───
async function logout() {
    await fetch(`${API}/api/auth/logout`, { method: 'POST', credentials: 'include' });
    currentUser = null;
    showScreen('login');
}

// ─── Modal helpers ───
function openModal(id) { document.getElementById(id).classList.remove('hidden'); }
function closeModal(id) { document.getElementById(id).classList.add('hidden'); }
document.querySelectorAll('.modal-overlay').forEach(o => {
    o.addEventListener('click', e => { if (e.target === o) o.classList.add('hidden'); });
});

// ─── Utility ───
function escHtml(s) {
    return String(s || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}
function escAttr(s) { return escHtml(s).replace(/'/g, '&#39;'); }
function showErr(el, msg) { el.textContent = msg; el.style.display = 'block'; }
function emptyRow(cols, msg) {
    return `<tr><td colspan="${cols}" style="text-align:center;color:var(--text-muted);padding:2rem">${msg}</td></tr>`;
}
function relTime(iso) {
    const d = new Date(iso), diff = Date.now() - d.getTime();
    if (diff < 60000) return 'just now';
    if (diff < 3600000) return `${Math.floor(diff / 60000)}m ago`;
    if (diff < 86400000) return `${Math.floor(diff / 3600000)}h ago`;
    return d.toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' });
}
