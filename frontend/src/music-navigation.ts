export interface MusicTrack {
  filename: string;
  title: string;
  artist: string;
  size_mb?: number;
  path?: string;
  source_folder?: string;
}

interface Player {
  current(): MusicTrack | null;
  play(track: MusicTrack, url?: string): void;
  stop(): void;
}

function trackKey(track: MusicTrack | null) {
  return track?.path || track?.filename || "";
}

export async function navigateTrack(direction: "next" | "prev", player: Player): Promise<void> {
  const previous = trackKey(player.current());
  try {
    const response = await fetch("/api/music/" + direction, { method: "POST" });
    if (!response.ok) return;
    const data = await response.json() as { track?: MusicTrack | null; url?: string };
    // A missing track leaves playback alone. An explicit null ends the queue.
    if (data.track === null) {
      player.stop();
    } else if (data.track) {
      const next = trackKey(data.track);
      if (next !== previous && next === trackKey(player.current())) return;
      player.play(data.track, data.url);
    }
  } catch {
    console.warn("Music navigation failed", direction);
  }
}
