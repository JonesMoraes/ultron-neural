export function createNotice(element: HTMLElement) {
  let timer: ReturnType<typeof setTimeout> | undefined;

  function cancel() {
    if (timer !== undefined) clearTimeout(timer);
    timer = undefined;
    element.style.opacity = "0";
  }

  function show(message: string, duration: number, info = false) {
    cancel();
    element.classList.toggle("is-info", info);
    element.textContent = message
      .replace(/\b(Bearer\s+)[^\s,;]+/gi, "$1[redacted]")
      .replace(/((?:api[_-]?key|token|password)\s*[=:]\s*)[^\s&,;]+/gi, "$1[redacted]");
    element.style.opacity = "1";
    timer = setTimeout(cancel, duration);
  }

  return Object.assign(show, { cancel });
}
