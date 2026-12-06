import { useNavigate } from 'react-router-dom'
import { UserRound, Clock } from 'lucide-react'
import { Badge, Button } from '@/components/ui'
import { BrollBackLink, BrollFormatIcon, BrollPageShell } from './BrollPageShell'

export default function BrollTalkingHead() {
  const navigate = useNavigate()

  return (
    <BrollPageShell maxWidth="max-w-lg">
      <div className="pt-12 text-center">
        <BrollBackLink to="/broll" label="B-Roll Editor" />
        <div className="mx-auto mb-6 mt-8">
          <BrollFormatIcon icon={UserRound} className="mx-auto h-16 w-16 [&_svg]:h-8 [&_svg]:w-8" />
        </div>
        <Badge tone="amber" className="mb-4">
          <Clock className="mr-1 inline h-3 w-3" />
          Coming soon
        </Badge>
        <h1 className="mb-2 text-xl font-semibold text-zinc-900">Talking Head Cutaway</h1>
        <p className="text-[13px] leading-relaxed text-zinc-600">
          Auto-trim reaction shots and speaker inserts for b-roll cutaways.
          Use Vertical Shorts for the full library and variant workflow.
        </p>
        <Button
          variant="primary"
          size="md"
          className="mt-6"
          onClick={() => navigate('/broll/studio/shorts_studio')}
        >
          Open Vertical Shorts studio
        </Button>
      </div>
    </BrollPageShell>
  )
}
