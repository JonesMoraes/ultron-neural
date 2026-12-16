interface CaptureControls {
  start(): void;
  stop(): void;
  toggle(): void;
}

interface CaptureEvent {
  type?: string;
  action?: string;
  active?: boolean;
  protected?: boolean;
}

interface CaptureHandlers {
  camera: CaptureControls;
  screen: CaptureControls;
  microphone(protectedMode?: boolean): void;
  isDuplicate(type: string, key: string): boolean;
}

// Both event streams share the same controls and duplicate suppression window.
export function createCaptureHandler(handlers: CaptureHandlers) {
  return (event: CaptureEvent): boolean => {
    const { type, action, active } = event;
    if (type === "mic_mode_toggle") {
      const mode = event.protected ?? active;
      if (!action && mode !== undefined && typeof mode !== "boolean") return true;
      const command = action || (mode === undefined ? "toggle" : mode ? "protected" : "open");
      if (handlers.isDuplicate(type, type + ":" + command)) return true;
      if (["protected", "enable", "on"].includes(command)) handlers.microphone(true);
      else if (["open", "disable", "off"].includes(command)) handlers.microphone(false);
      else if (command === "toggle") handlers.microphone();
      return true;
    }

    const camera = type === "camera_toggle";
    if (!camera && type !== "vision_toggle" && type !== "screen_vision_toggle") return false;
    const controls = camera ? handlers.camera : handlers.screen;
    const key = camera ? "camera_toggle" : "screen_vision_toggle";
    if (!action && active !== undefined && typeof active !== "boolean") return true;
    const fallback = camera
      ? (active === undefined ? "toggle" : active ? "enable" : "disable")
      : (active ? "start" : "stop");
    const command = action || fallback;
    if (handlers.isDuplicate(key, key + ":" + command)) return true;
    if (["enable", "open", "start"].includes(command)) controls.start();
    else if (["disable", "close", "stop"].includes(command)) controls.stop();
    else if (command === "toggle") controls.toggle();
    return true;
  };
}
