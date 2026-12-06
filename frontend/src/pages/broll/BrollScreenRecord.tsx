import { MonitorSmartphone } from 'lucide-react'
import { PageHeader } from '@/components/ui'
import { BrollBackLink, BrollPageShell } from './BrollPageShell'
import BrollPhoneComposite from './BrollPhoneComposite'

/** Screen Recording POV — same compositor as Phone Composite, reframed for app demos. */
export default function BrollScreenRecord() {
  return (
    <BrollPageShell maxWidth="max-w-6xl">
      <BrollBackLink to="/broll" label="All formats" />
      <PageHeader
        icon={<MonitorSmartphone className="h-5 w-5" />}
        title="Screen Recording POV"
        description="Drop a screen recording into a handheld device frame — perfect for app demos and scroll POV clips."
      />
      <BrollPhoneComposite embedded variant="screen_record" />
    </BrollPageShell>
  )
}
