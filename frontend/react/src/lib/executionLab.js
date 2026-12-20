import { isRstPost } from '@/lib/userOrgScope'

export function needsExecutionLabChoice(user) {
  return isRstPost(user)
}
