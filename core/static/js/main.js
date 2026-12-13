/* Chivalry Concepts - shared site shell JS
 * - Mobile nav toggle (accessible)
 * - Scroll-reveal (IntersectionObserver, degrades gracefully)
 * - Hero rotating word (respects reduced motion)
 * - Subtle header elevation on scroll (rAF throttled)
 */
(() => {
  const doc = document.documentElement;
  doc.classList.add('js');

  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)');

  // Header scroll state
  const header = document.querySelector('[data-header]');
  const syncHeader = () => {
    if (!header) return;
    header.classList.toggle('is-scrolled', window.scrollY > 10);
  };
  let ticking = false;
  window.addEventListener('scroll', () => {
    if (ticking) return;
    ticking = true;
    window.requestAnimationFrame(() => {
      syncHeader();
      ticking = false;
    });
  }, { passive: true });
  syncHeader();

  // Mobile navigation
  const toggle = document.querySelector('[data-nav-toggle]');
  const menu = document.querySelector('[data-nav-menu]');
  if (toggle && menu) {
    const setOpen = (open) => {
      toggle.setAttribute('aria-expanded', String(open));
      menu.classList.toggle('is-open', open);
      doc.classList.toggle('nav-open', open);
    };

    toggle.addEventListener('click', () => {
      const open = toggle.getAttribute('aria-expanded') === 'true';
      setOpen(!open);
    });

    menu.addEventListener('click', (e) => {
      const link = e.target.closest('a');
      if (link) setOpen(false);
    });

    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && toggle.getAttribute('aria-expanded') === 'true') {
        setOpen(false);
        toggle.focus();
      }
    });

    window.addEventListener('resize', () => {
      if (window.innerWidth > 900) setOpen(false);
    });
  }

  // Project gallery lightbox
  const galleryTriggers = Array.from(
    document.querySelectorAll('[data-project-gallery-trigger]')
  );
  const coverTrigger = document.querySelector('[data-project-cover-trigger]');
  const lightbox = document.querySelector('[data-project-lightbox]');
  const lightboxImage = lightbox?.querySelector('[data-lightbox-image]');
  const lightboxCaption = lightbox?.querySelector('[data-lightbox-caption-display]');
  const lightboxClose = lightbox?.querySelector('[data-lightbox-close]');
  const lightboxPrevious = lightbox?.querySelector('[data-lightbox-previous]');
  const lightboxNext = lightbox?.querySelector('[data-lightbox-next]');

  if (
    (galleryTriggers.length || coverTrigger)
    && lightbox instanceof HTMLDialogElement
    && lightboxImage
    && lightboxCaption
  ) {
    let activeGalleryIndex = 0;

    const showLightboxImage = (trigger) => {
      const sourceImage = trigger.querySelector('img');
      if (!sourceImage) return;

      lightboxImage.src = sourceImage.currentSrc || sourceImage.src;
      lightboxImage.alt = sourceImage.alt;
      lightboxCaption.textContent = trigger.dataset.lightboxCaption || '';
      lightboxCaption.hidden = !lightboxCaption.textContent;
    };

    const showGalleryImage = (index) => {
      activeGalleryIndex = (index + galleryTriggers.length) % galleryTriggers.length;
      showLightboxImage(galleryTriggers[activeGalleryIndex]);
    };

    const openLightbox = (trigger, galleryIndex = null) => {
      if (galleryIndex === null) {
        showLightboxImage(trigger);
        if (lightboxPrevious) lightboxPrevious.hidden = true;
        if (lightboxNext) lightboxNext.hidden = true;
      } else {
        activeGalleryIndex = galleryIndex;
        showGalleryImage(galleryIndex);
        if (lightboxPrevious) lightboxPrevious.hidden = false;
        if (lightboxNext) lightboxNext.hidden = false;
      }
      if (!lightbox.open) lightbox.showModal();
    };

    galleryTriggers.forEach((trigger, index) => {
      trigger.addEventListener('click', () => openLightbox(trigger, index));
    });
    coverTrigger?.addEventListener('click', () => openLightbox(coverTrigger));

    lightboxPrevious?.addEventListener('click', () => {
      if (!lightboxPrevious.hidden) showGalleryImage(activeGalleryIndex - 1);
    });
    lightboxNext?.addEventListener('click', () => {
      if (!lightboxNext.hidden) showGalleryImage(activeGalleryIndex + 1);
    });
    lightboxClose?.addEventListener('click', () => lightbox.close());

    lightbox.addEventListener('click', (event) => {
      if (event.target !== lightbox) return;
      const bounds = lightbox.getBoundingClientRect();
      if (
        event.clientX < bounds.left
        || event.clientX > bounds.right
        || event.clientY < bounds.top
        || event.clientY > bounds.bottom
      ) {
        lightbox.close();
      }
    });

    document.addEventListener('keydown', (event) => {
      if (!lightbox.open) return;
      if (event.key === 'Escape') {
        event.preventDefault();
        lightbox.close();
      } else if (
        event.key === 'ArrowLeft'
        && lightboxPrevious
        && !lightboxPrevious.hidden
      ) {
        event.preventDefault();
        showGalleryImage(activeGalleryIndex - 1);
      } else if (
        event.key === 'ArrowRight'
        && lightboxNext
        && !lightboxNext.hidden
      ) {
        event.preventDefault();
        showGalleryImage(activeGalleryIndex + 1);
      }
    });
  }

  // Hero rotating word (home only)
  const changingText = document.getElementById('changing-text');
  if (changingText && !reduceMotion.matches) {
    const words = ['Brand identities.', 'Creative campaigns.', 'Digital experiences.', 'Web applications.'];
    let i = 0;
    const rotate = () => {
      changingText.classList.add('is-changing');
      window.setTimeout(() => {
      i = (i + 1) % words.length;
      changingText.textContent = words[i];
        changingText.classList.remove('is-changing');
      }, 320);
    };
    window.setInterval(rotate, 2800);
  }

  // Scroll reveal
  const revealTargets = document.querySelectorAll('.reveal, .fade-up, .fade-left, .fade-right');
  const show = (el) => el.classList.add('show', 'active', 'is-visible');

  if (!revealTargets.length) return;

  if (reduceMotion.matches || !('IntersectionObserver' in window)) {
    revealTargets.forEach(show);
    return;
  }

  // reveal elements already in view on load, observe the rest
  const observer = new IntersectionObserver((entries, obs) => {
    entries.forEach((entry) => {
      if (entry.isIntersecting) {
        show(entry.target);
        obs.unobserve(entry.target);
      }
    });
  }, { threshold: 0.15, rootMargin: '0px 0px -40px 0px' });

  revealTargets.forEach((el) => observer.observe(el));
})();
