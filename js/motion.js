// Gentle scroll motion for the Field Journal pages.
// - Sections fade up once as they come into view (.reveal -> .is-visible).
// - The hero photo moves slower than the page (parallax).
// Nothing is hidden unless this script runs, and nothing moves for people who ask for reduced motion.
(function () {
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  if (!('IntersectionObserver' in window)) return;

  document.documentElement.classList.add('js');

  var observer = new IntersectionObserver(function (entries) {
    entries.forEach(function (entry) {
      if (entry.isIntersecting) {
        entry.target.classList.add('is-visible');
        observer.unobserve(entry.target);
      }
    });
  }, { threshold: 0.15, rootMargin: '0px 0px -40px 0px' });

  document.querySelectorAll('.reveal').forEach(function (el) { observer.observe(el); });

  var hero = document.querySelector('.j-hero');
  var heroImg = document.querySelector('.j-hero-img');
  if (!hero || !heroImg) return;

  var ticking = false;
  function update() {
    var y = window.scrollY;
    if (y < hero.offsetHeight) {
      heroImg.style.transform = 'translate3d(0,' + (y * 0.4).toFixed(1) + 'px,0)';
    }
    ticking = false;
  }
  window.addEventListener('scroll', function () {
    if (!ticking) { window.requestAnimationFrame(update); ticking = true; }
  }, { passive: true });
})();
