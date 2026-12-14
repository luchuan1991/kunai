/* 正文和目录均在 HTML 中，可直接阅读或打印。 */
(() => {
  const print = document.querySelector('#print');
  if (print) {
    print.hidden = false;
    print.onclick = () => window.print();
  }
  const menu = document.querySelector('.rail details');
  const links = [...menu.querySelectorAll('a')];
  const sections = links.map(link => document.getElementById(link.hash.slice(1)));
  const narrow = matchMedia('(max-width: 800px)');
  const header = document.querySelector('.top');
  function resize() {
    menu.open = !narrow.matches;
    highlight();
  }
  function highlight() {
    const offset = header.offsetHeight + (narrow.matches ? 50 : 0) + 50;
    const bottom = window.scrollY + innerHeight >= document.documentElement.scrollHeight - 2;
    let active = bottom ? sections.length - 1 : 0;
    if (!bottom) sections.forEach((section, i) => {
      if (section.getBoundingClientRect().top <= offset) active = i;
    });
    if (links[active].hasAttribute('aria-current')) return;
    links.forEach(link => link.removeAttribute('aria-current'));
    links[active].setAttribute('aria-current', 'location');
  }
  menu.addEventListener('click', event => {
    if (narrow.matches && event.target.closest('a')) menu.open = false;
  });
  menu.addEventListener('keydown', event => {
    if (event.key === 'Escape' && menu.open) {
      menu.open = false;
      menu.querySelector('summary').focus();
    }
  });
  narrow.addEventListener('change', resize);
  window.addEventListener('scroll', highlight, { passive: true });
  window.addEventListener('resize', highlight);
  resize();
})();
