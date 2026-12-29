const revealElements = document.querySelectorAll('.reveal');

const observer = new IntersectionObserver((entries) => {
  entries.forEach((entry) => {
    if (entry.isIntersecting) {
      entry.target.classList.add('in-view');
      observer.unobserve(entry.target);
    }
  });
}, { threshold: 0.12 });

revealElements.forEach((el, index) => {
  el.style.transitionDelay = `${index * 70}ms`;
  observer.observe(el);
});

function formatDuration(months) {
  const years = Math.floor(months / 12);
  const remainder = months % 12;
  const parts = [];
  if (years) parts.push(`${years} year${years === 1 ? '' : 's'}`);
  if (remainder) parts.push(`${remainder} month${remainder === 1 ? '' : 's'}`);
  return parts.join(' and ') || '0 months';
}

function updateExperience(asOf = new Date()) {
  const roles = document.querySelectorAll('[data-role]');
  if (!roles.length) return;

  const calendar = new Intl.DateTimeFormat('en', {
    year: 'numeric', month: 'numeric', timeZone: 'Asia/Kolkata',
  });
  const today = Object.fromEntries(calendar.formatToParts(asOf).map(part => [part.type, part.value]));
  const currentMonth = Number(today.year) * 12 + Number(today.month);
  const monthIndex = time => {
    const [year, month] = time.dateTime.split('-').map(Number);
    return year * 12 + month;
  };

  // Count both endpoint months and count overlapping roles only once.
  const months = { total: new Set(), industry: new Set(), research: new Set() };
  for (const role of roles) {
    const [start, end] = role.querySelectorAll('time');
    const first = monthIndex(start);
    const last = end ? Math.min(monthIndex(end), currentMonth) : currentMonth;
    const tenure = role.querySelector('[data-tenure]');
    if (tenure) tenure.textContent = formatDuration(Math.max(0, last - first + 1));
    for (let month = first; month <= last; month++) {
      months.total.add(month);
      months[role.dataset.role].add(month);
    }
  }

  for (const summary of document.querySelectorAll('[data-duration]')) {
    summary.textContent = formatDuration(months[summary.dataset.duration].size);
  }
}

updateExperience();
