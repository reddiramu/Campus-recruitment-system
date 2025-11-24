// Form Validation Functions
function validateEmail(email) {
    const re = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    return re.test(email);
}

function validatePassword(password) {
    return password.length >= 8;
}

// Login Form Handler
async function handleLogin(event) {
    event.preventDefault();
    
    const email = document.getElementById('email');
    const password = document.getElementById('password');
    const userType = document.querySelector('input[name="userType"]:checked');
    const loginButton = document.getElementById('loginButton');
    const spinner = loginButton.querySelector('.spinner-border');
    
    // Reset validation states
    email.classList.remove('is-invalid');
    password.classList.remove('is-invalid');
    
    // Validate inputs
    let isValid = true;
    
    if (!validateEmail(email.value)) {
        email.classList.add('is-invalid');
        isValid = false;
    }
    
    if (!validatePassword(password.value)) {
        password.classList.add('is-invalid');
        isValid = false;
    }
    
    if (!userType) {
        showAlert('Please select a user type', 'error');
        isValid = false;
    }
    
    if (!isValid) return false;
    
    try {
        // Show loading state
        loginButton.disabled = true;
        spinner.classList.remove('d-none');
        
        const response = await fetch('/login', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/x-www-form-urlencoded',
            },
            body: new URLSearchParams({
                email: email.value,
                password: password.value,
                userType: userType.value
            })
        });

        const result = await response.json();
        
        if (result.success) {
            window.location.href = '/dashboard';
        } else {
            showAlert(result.message || 'Invalid credentials', 'error');
        }
    } catch (error) {
        console.error('Login error:', error);
        showAlert('An error occurred during login. Please try again.', 'error');
    } finally {
        // Reset loading state
        loginButton.disabled = false;
        spinner.classList.add('d-none');
    }
    
    return false;
}

// Job Application Handler
async function applyForJob(jobId) {
    try {
        const response = await fetch(`/apply-job/${jobId}`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            }
        });

        const result = await response.json();
        showAlert(result.message, result.success ? 'success' : 'error');

        if (result.success) {
            // Update UI to show applied status
            const applyButton = document.querySelector(`[data-job-id="${jobId}"]`);
            if (applyButton) {
                applyButton.disabled = true;
                applyButton.textContent = 'Applied';
                applyButton.classList.replace('btn-primary', 'btn-success');
            }
        }
    } catch (error) {
        console.error('Application error:', error);
        showAlert('An error occurred while applying. Please try again.', 'error');
    }
}

// Job Posting Handler
async function handleJobPost(event) {
    event.preventDefault();
    
    const form = event.target;
    const submitButton = form.querySelector('button[type="submit"]');
    const spinner = submitButton.querySelector('.spinner-border');
    
    try {
        submitButton.disabled = true;
        spinner.classList.remove('d-none');
        
        const formData = new FormData(form);
        const response = await fetch('/post-job', {
            method: 'POST',
            body: formData
        });

        const result = await response.json();
        
        if (result.success) {
            showAlert('Job posted successfully!', 'success');
            window.location.href = '/jobs';
        } else {
            showAlert(result.message || 'Error posting job', 'error');
        }
    } catch (error) {
        console.error('Job posting error:', error);
        showAlert('An error occurred while posting the job. Please try again.', 'error');
    } finally {
        submitButton.disabled = false;
        spinner.classList.add('d-none');
    }
    
    return false;
}

// Alert Helper Function
function showAlert(message, type = 'info') {
    const alertContainer = document.getElementById('alertContainer') || createAlertContainer();
    const alert = document.createElement('div');
    alert.className = `alert alert-${type} alert-dismissible fade show`;
    alert.innerHTML = `
        ${message}
        <button type="button" class="btn-close" data-bs-dismiss="alert" aria-label="Close"></button>
    `;
    alertContainer.appendChild(alert);

    // Auto-dismiss after 5 seconds
    setTimeout(() => {
        alert.classList.remove('show');
        setTimeout(() => alert.remove(), 150);
    }, 5000);
}

function createAlertContainer() {
    const container = document.createElement('div');
    container.id = 'alertContainer';
    container.className = 'alert-container';
    document.body.insertBefore(container, document.body.firstChild);
    return container;
}

// Add event listeners when document is loaded
document.addEventListener('DOMContentLoaded', function() {
    // Login form validation
    const emailInput = document.getElementById('email');
    const passwordInput = document.getElementById('password');

    if (emailInput) {
        emailInput.addEventListener('input', function() {
            this.classList.remove('is-invalid');
            if (this.value && !validateEmail(this.value)) {
                this.classList.add('is-invalid');
            }
        });
    }

    if (passwordInput) {
        passwordInput.addEventListener('input', function() {
            this.classList.remove('is-invalid');
            if (this.value && !validatePassword(this.value)) {
                this.classList.add('is-invalid');
            }
        });
    }

    // Job posting form
    const jobForm = document.getElementById('jobPostForm');
    if (jobForm) {
        jobForm.addEventListener('submit', handleJobPost);
    }

    // Initialize tooltips
    const tooltips = document.querySelectorAll('[data-bs-toggle="tooltip"]');
    tooltips.forEach(tooltip => {
        new bootstrap.Tooltip(tooltip);
    });
}); 