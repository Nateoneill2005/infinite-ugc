/** Routes to simple shorts UI or full editor based on format + ?advanced=1 */
import { useParams, useSearchParams } from 'react-router-dom'
import BrollAvatarEditor from './BrollAvatarEditor'
import BrollSimpleShorts from './BrollSimpleShorts'

export default function BrollStudioEditor() {
  const { formatId } = useParams<{ formatId?: string }>()
  const [search] = useSearchParams()
  const advanced = search.get('advanced') === '1'

  if (formatId === 'shorts_studio' && !advanced) {
    return (
      <div className="h-full min-h-0">
        <BrollSimpleShorts />
      </div>
    )
  }
  return <BrollAvatarEditor />
}
