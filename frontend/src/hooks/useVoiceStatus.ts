import { useQuery } from '@tanstack/react-query'
import { voiceStatus } from '../services/voice'

export function useVoiceStatus() {
  return useQuery({ queryKey: ['voice-status'], queryFn: voiceStatus, staleTime: Infinity, retry: false })
}
