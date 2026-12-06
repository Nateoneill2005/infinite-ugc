import { Music2 } from "lucide-react";
import { Card, SectionHeader } from "@/components/ui";
import { MusicGenrePicker } from "./MusicGenrePicker";
import type { MusicSelection, MusicVibeHints } from "./types";

export function WorkflowMusicSection({
  durationS = 15,
  selection,
  onSelect,
  vibeHints,
  videoPath,
  description = "Pick background music before opening Studio — auto-edit will mux it under dialogue.",
  compact = false,
}: {
  durationS?: number;
  selection: MusicSelection | null;
  onSelect: (sel: MusicSelection | null) => void;
  vibeHints?: MusicVibeHints;
  videoPath?: string | null;
  description?: string;
  compact?: boolean;
}) {
  if (compact) {
    return (
      <div className="rounded-lg border border-zinc-200 bg-zinc-50 p-4 space-y-3">
        <SectionHeader
          title={
            <span className="inline-flex items-center gap-2">
              <Music2 className="h-3.5 w-3.5 text-zinc-500" />
              Background music
            </span>
          }
          description={description}
        />
        <MusicGenrePicker
          durationS={durationS}
          selection={selection}
          onSelect={onSelect}
          vibeHints={vibeHints}
          videoPath={videoPath}
        />
      </div>
    );
  }

  return (
    <Card className="p-4 space-y-3">
      <SectionHeader
        title={
          <span className="inline-flex items-center gap-2">
            <Music2 className="h-3.5 w-3.5 text-zinc-500" />
            Background music
          </span>
        }
        description={description}
      />
      <MusicGenrePicker
        durationS={durationS}
        selection={selection}
        onSelect={onSelect}
        vibeHints={vibeHints}
        videoPath={videoPath}
      />
    </Card>
  );
}
