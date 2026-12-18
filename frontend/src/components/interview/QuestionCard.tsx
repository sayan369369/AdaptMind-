import Skeleton from '../ui/Skeleton'

type QuestionCardProps = {
  question: string
  loading: boolean
}

export default function QuestionCard({ question, loading }: QuestionCardProps) {
  return (
    <div className="min-h-24 rounded-lg border border-line bg-subtle p-4 leading-relaxed">
      {loading ? (
        <div className="space-y-2">
          <Skeleton className="h-4" />
          <Skeleton className="h-4 w-2/3" />
          <Skeleton className="h-4 w-1/3" />
        </div>
      ) : (
        <div className="whitespace-pre-wrap text-ink">{question}</div>
      )}
    </div>
  )
}


