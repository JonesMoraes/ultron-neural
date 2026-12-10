/**
 * Auto-ajuste das abas.
 *
 * Mantém indicadores deslizantes e a aba ativa coerentes com o layout real quando
 * a janela muda de tamanho, o zoom/DPI muda, as fontes terminam de carregar ou uma
 * gaveta é aberta (a faixa deixa de ter tamanho zero).
 */

export type TabStripSync = () => void;

export const TAB_STRIP_SELECTORS = [
  ".agenda-tabs",
  ".settings-nav-tabs",
  ".integration-tabs",
  ".voice-persona-tabs",
  ".face-backdrop-tabs",
] as const;

const STRIP_SELECTOR = TAB_STRIP_SELECTORS.join(", ");
const TAB_BUTTON_SELECTOR = ".agenda-tab-btn, .settings-tab-btn, .voice-persona-tab, .face-backdrop-tab";
const ACTIVE_SELECTOR = ".is-active, [aria-selected='true'], [aria-pressed='true']";

/** Rola a própria faixa (sem mexer na página) até a aba ativa ficar visível. */
export function revealActiveTab(strip: HTMLElement): void {
  if (strip.clientWidth === 0 || strip.clientHeight === 0) return;
  const active = strip.querySelector<HTMLElement>(ACTIVE_SELECTOR);
  if (!active) return;
  const stripRect = strip.getBoundingClientRect();
  const activeRect = active.getBoundingClientRect();
  if (activeRect.width === 0 || activeRect.height === 0) return;
  if (activeRect.left < stripRect.left) strip.scrollLeft -= stripRect.left - activeRect.left;
  else if (activeRect.right > stripRect.right) strip.scrollLeft += activeRect.right - stripRect.right;
  if (activeRect.top < stripRect.top) strip.scrollTop -= stripRect.top - activeRect.top;
  else if (activeRect.bottom > stripRect.bottom) strip.scrollTop += activeRect.bottom - stripRect.bottom;
}

export interface TabAutofit {
  /** Procura faixas novas e reajusta todas no próximo quadro. */
  refresh: () => void;
  dispose: () => void;
}

/**
 * @param hooks ressincronizadores por seletor de faixa (ex.: indicador deslizante da Agenda).
 *   Rodam só quando o layout muda; cliques apenas mantêm a aba ativa visível, para não
 *   cancelar a animação de mola do indicador.
 */
export function initTabAutofit(hooks: Partial<Record<string, TabStripSync>> = {}): TabAutofit {
  const strips = new Set<HTMLElement>();
  const observed = new WeakSet<Element>();
  const pending = new Map<HTMLElement, boolean>();
  let frame = 0;

  const runStrip = (strip: HTMLElement, runHooks: boolean): void => {
    if (runHooks) {
      for (const selector of TAB_STRIP_SELECTORS) {
        if (!strip.matches(selector)) continue;
        try {
          hooks[selector]?.();
        } catch (error) {
          console.warn("[tab-autofit] falha ao ressincronizar", selector, error);
        }
      }
    }
    revealActiveTab(strip);
  };

  const flush = (): void => {
    frame = 0;
    const batch = [...pending];
    pending.clear();
    for (const [strip, runHooks] of batch) runStrip(strip, runHooks);
  };

  const schedule = (strip: HTMLElement | null, runHooks: boolean): void => {
    const targets = strip ? [strip] : [...strips];
    for (const target of targets) pending.set(target, runHooks || pending.get(target) === true);
    if (!frame && targets.length) frame = requestAnimationFrame(flush);
  };

  const closestStrip = (node: Element): HTMLElement | null =>
    node.matches(STRIP_SELECTOR) ? (node as HTMLElement) : (node.closest(STRIP_SELECTOR) as HTMLElement | null);

  const resizeObserver =
    typeof ResizeObserver === "function"
      ? new ResizeObserver((entries) => {
          for (const entry of entries) {
            const strip = closestStrip(entry.target);
            if (strip) schedule(strip, true);
          }
        })
      : null;

  const adopt = (): void => {
    document.querySelectorAll<HTMLElement>(STRIP_SELECTOR).forEach((strip) => {
      strips.add(strip);
      const targets = [strip, ...Array.from(strip.querySelectorAll<HTMLElement>(TAB_BUTTON_SELECTOR))];
      for (const target of targets) {
        if (observed.has(target)) continue;
        observed.add(target);
        resizeObserver?.observe(target);
      }
    });
  };

  const refresh = (): void => {
    adopt();
    schedule(null, true);
  };

  const onClick = (event: Event): void => {
    const target = event.target as Element | null;
    const strip = target?.closest ? closestStrip(target) : null;
    if (strip) schedule(strip, false);
  };

  window.addEventListener("resize", refresh);
  window.visualViewport?.addEventListener("resize", refresh);
  document.addEventListener("click", onClick, true);
  document.fonts?.addEventListener?.("loadingdone", refresh);
  void document.fonts?.ready?.then(refresh);

  adopt();
  schedule(null, true);

  return {
    refresh,
    dispose: () => {
      window.removeEventListener("resize", refresh);
      window.visualViewport?.removeEventListener("resize", refresh);
      document.removeEventListener("click", onClick, true);
      document.fonts?.removeEventListener?.("loadingdone", refresh);
      resizeObserver?.disconnect();
      if (frame) cancelAnimationFrame(frame);
      frame = 0;
      pending.clear();
      strips.clear();
    },
  };
}
