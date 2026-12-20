import { isRstPost } from '@/lib/userOrgScope'

export function canCreateLabExecution(user) {
  return Boolean(user) && !isRstPost(user)
}
