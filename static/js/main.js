// CyberAware - Main JavaScript

document.addEventListener('DOMContentLoaded', function () {

    // ── Current Date ──────────────────────────────────
    var dateEl = document.getElementById('currentDate');
    if (dateEl) {
        var now = new Date();
        dateEl.textContent = now.toLocaleDateString('en-GB', {
            weekday: 'short', day: 'numeric', month: 'short', year: 'numeric'
        });
    }

    // ── Auto-dismiss flash alerts ─────────────────────
    setTimeout(function () {
        document.querySelectorAll('.flash-container .alert').forEach(function (el) {
            var bsAlert = bootstrap.Alert.getOrCreateInstance(el);
            bsAlert.close();
        });
    }, 5000);

    // ── Confirm delete buttons ─────────────────────────
    document.querySelectorAll('[data-confirm]').forEach(function (btn) {
        btn.addEventListener('click', function (e) {
            if (!confirm(this.getAttribute('data-confirm'))) {
                e.preventDefault();
            }
        });
    });

    // ── Sidebar active link highlight ────────────────
    var currentPath = window.location.pathname;
    document.querySelectorAll('.sidebar-link').forEach(function (link) {
        if (link.getAttribute('href') === currentPath) {
            link.classList.add('active');
        }
    });

    // ── Quiz form: prevent leaving mid-quiz ───────────
    var quizForm = document.getElementById('quizForm');
    if (quizForm) {
        var quizSubmitted = false;
        quizForm.addEventListener('submit', function () {
            quizSubmitted = true;
        });
        window.addEventListener('beforeunload', function (e) {
            if (!quizSubmitted) {
                e.preventDefault();
                e.returnValue = 'You have an unfinished quiz. Are you sure you want to leave?';
            }
        });
    }

    // ── Card hover effects ────────────────────────────
    document.querySelectorAll('.course-card').forEach(function (card) {
        card.addEventListener('mouseenter', function () {
            this.style.transform = 'translateY(-4px)';
        });
        card.addEventListener('mouseleave', function () {
            this.style.transform = 'translateY(0)';
        });
    });

});

// ── Toggle password visibility ─────────────────────────
function togglePassword(inputId, btn) {
    var input = document.getElementById(inputId);
    var icon = btn.querySelector('i');
    if (input.type === 'password') {
        input.type = 'text';
        icon.classList.remove('fa-eye');
        icon.classList.add('fa-eye-slash');
    } else {
        input.type = 'password';
        icon.classList.remove('fa-eye-slash');
        icon.classList.add('fa-eye');
    }
}
