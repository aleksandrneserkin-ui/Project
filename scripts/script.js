(function () {
    const modal          = document.getElementById('authModal');
    const openBtn        = document.getElementById('openAuth');
    const closeBtn       = document.getElementById('closeAuth');
    const tabBtns        = document.querySelectorAll('.tab-btn');
    const formLogin      = document.getElementById('formLogin');
    const formRegister   = document.getElementById('formRegister');
    const loginError     = document.getElementById('loginError');
    const registerError  = document.getElementById('registerError');
    const authNotice     = document.getElementById('authNotice');

    const userBadge  = document.getElementById('userBadge');
    const userNameEl = document.getElementById('userName');
    const logoutBtn  = document.getElementById('logoutBtn');

    /* ---------- Обёртка над fetch ---------- */

    async function api(path, options = {}) {
        const res = await fetch(path, {
            credentials: 'same-origin',
            headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
            ...options,
        });
        let data = null;
        try { data = await res.json(); } catch (e) { /* ignore */ }
        if (!res.ok) {
            const err = new Error((data && data.error) || 'Ошибка запроса');
            err.status = res.status;
            throw err;
        }
        return data;
    }

    /* ---------- UI ---------- */

    function showError(el, message) { if (!el) return; el.textContent = message; el.hidden = false; }
    function hideError(el)          { if (!el) return; el.textContent = '';      el.hidden = true;  }

    function showNotice(el, message) { if (!el) return; el.textContent = message; el.hidden = false; }
    function hideNotice(el)          { if (!el) return; el.textContent = '';      el.hidden = true;  }

    /* ---------- Валидация email ---------- */
    /* Правила:
       • локальная часть: буквы/цифры/._%+-
       • домен:           буквы/цифры/дефис/точка, минимум одна точка
       • TLD:             минимум 2 буквы
       • общая длина:     ≤ 254 символов
    */
    const EMAIL_RE = /^[A-Za-z0-9._%+\-]+@[A-Za-z0-9](?:[A-Za-z0-9\-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9\-]*[A-Za-z0-9])?)+$/;

    function isValidEmail(value) {
        return !!value && value.length <= 254 && EMAIL_RE.test(value);
    }

    function setLoggedIn(user) {
        document.body.classList.add('authenticated');
        if (openBtn)    openBtn.hidden = true;
        if (userBadge)  userBadge.hidden = false;
        if (userNameEl) userNameEl.textContent = user.name || user.email;
        document.dispatchEvent(new CustomEvent('auth:change', { detail: { user } }));
    }

    function setLoggedOut() {
        document.body.classList.remove('authenticated');
        if (openBtn)    openBtn.hidden = false;
        if (userBadge)  userBadge.hidden = true;
        if (userNameEl) userNameEl.textContent = '';
        document.dispatchEvent(new CustomEvent('auth:change', { detail: { user: null } }));
    }

    /* ---------- Модалка ---------- */

    function openModal() {
        if (!modal) return;
        modal.classList.add('open');
        modal.setAttribute('aria-hidden', 'false');
        document.body.classList.add('modal-open');
    }

    function closeModal() {
        if (!modal) return;
        modal.classList.remove('open');
        modal.setAttribute('aria-hidden', 'true');
        document.body.classList.remove('modal-open');
        hideError(loginError);
        hideError(registerError);
        hideNotice(authNotice);
        if (formLogin)    formLogin.reset();
        if (formRegister) formRegister.reset();
    }

    if (openBtn)  openBtn.addEventListener('click', openModal);
    if (closeBtn) closeBtn.addEventListener('click', closeModal);

    if (modal) {
        modal.addEventListener('click', (e) => { if (e.target === modal) closeModal(); });
        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape' && modal.classList.contains('open')) closeModal();
        });
    }

    /* ---------- Табы ---------- */

    /* Переключение «Вход»/«Регистрация»; шаг 6 сценария использует
       switchTab('login') после успешной регистрации. */
    function switchTab(tab) {
        tabBtns.forEach((b) => b.classList.toggle('active', b.dataset.tab === tab));
        if (formLogin)    formLogin.classList.toggle('active', tab === 'login');
        if (formRegister) formRegister.classList.toggle('active', tab === 'register');
        hideError(loginError);
        hideError(registerError);
    }

    tabBtns.forEach((btn) => {
        btn.addEventListener('click', () => {
            switchTab(btn.dataset.tab);
            hideNotice(authNotice);   // ручное переключение: уведомление не нужно
        });
    });

    /* ---------- Вход ---------- */

    if (formLogin) {
        formLogin.addEventListener('submit', async (e) => {
            e.preventDefault();
            hideError(loginError);

            const email    = formLogin.email.value.trim().toLowerCase();
            const password = formLogin.password.value;

            if (!email || !password) {
                showError(loginError, 'Заполните все поля');
                return;
            }
            if (!isValidEmail(email)) {
                showError(loginError, 'Введите корректный email');
                return;
            }

            try {
                const data = await api('/api/login', {
                    method: 'POST',
                    body: JSON.stringify({ email, password }),
                });
                hideNotice(authNotice);   // уведомление после регистрации больше не нужно
                setLoggedIn(data.user);
                closeModal();
            } catch (err) {
                showError(loginError, err.message);
            }
        });
    }

    /* ---------- Регистрация ---------- */

    if (formRegister) {
        formRegister.addEventListener('submit', async (e) => {
            e.preventDefault();
            hideError(registerError);

            const name     = formRegister.name.value.trim();
            const email    = formRegister.email.value.trim().toLowerCase();
            const password = formRegister.password.value;

            if (!name || !email || !password) {
                showError(registerError, 'Заполните все поля');
                return;
            }
            if (!isValidEmail(email)) {
                showError(registerError, 'Введите корректный email');
                return;
            }
            if (password.length < 6) {
                showError(registerError, 'Пароль должен быть не короче 6 символов');
                return;
            }

            try {
                /* Шаги 3-5: POST /api/register -> 201 Created + JSON пользователя.
                   Сессию при регистрации API НЕ создаёт: вход выполняется
                   отдельным шагом через /api/login (сессии сайта). */
                await api('/api/register', {
                    method: 'POST',
                    body: JSON.stringify({ name, email, password }),
                });

                /* Шаг 6: остаёмся на этой же странице, переключаемся
                   на вкладку «Вход» и показываем уведомление. */
                formRegister.reset();
                switchTab('login');
                showNotice(authNotice, 'Аккаунт создан! Теперь войдите, используя ваш email и пароль.');
            } catch (err) {
                showError(registerError, err.message);
            }
        });
    }

    /* ---------- Выход ---------- */

    if (logoutBtn) {
        logoutBtn.addEventListener('click', async () => {
            try { await api('/api/logout', { method: 'POST' }); } catch (e) { /* ignore */ }
            setLoggedOut();
        });
    }

    /* ---------- Стартовое состояние: спрашиваем сервер ---------- */

    (async function restoreSession() {
        try {
            const data = await api('/api/me');
            setLoggedIn(data.user);
        } catch (e) {
            setLoggedOut();
        }
    })();
})();