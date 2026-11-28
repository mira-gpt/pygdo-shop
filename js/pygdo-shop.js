document.addEventListener('click', (event) => {
    const image = event.target.closest('[data-shop-full-image]');
    if (!image) return;
    const dialog = document.createElement('dialog');
    dialog.className = 'shop-image-zoom';
    dialog.setAttribute('aria-label', image.alt);
    const full = document.createElement('img');
    const close = document.createElement('button');
    close.type = 'button';
    close.className = 'shop-image-close';
    close.textContent = '×';
    close.setAttribute('aria-label', image.dataset.shopCloseLabel);
    full.src = image.dataset.shopFullImage;
    full.alt = image.alt;
    dialog.append(close, full);
    dialog.addEventListener('click', () => dialog.close());
    dialog.addEventListener('close', () => { dialog.remove(); image.focus(); });
    document.body.appendChild(dialog);
    dialog.showModal();
});
document.addEventListener('keydown', (event) => {
    if ((event.key === 'Enter' || event.key === ' ') && event.target.matches('[data-shop-full-image]')) {
        event.preventDefault();
        event.target.click();
    }
});
