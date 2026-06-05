import { http } from '@/api/http'

export interface FeatureFlags {
  pdf_source_preview_enabled: boolean
  multi_kb_enabled: boolean
  scoped_qa_enabled: boolean
  url_import_enabled: boolean
  folder_watch_enabled: boolean
  near_duplicate_detection_enabled: boolean
  conversation_export_enabled: boolean
  followup_suggestions_enabled: boolean
  voice_input_enabled: boolean
  tts_enabled: boolean
  knowledge_graph_enabled: boolean
  multimodal_enabled: boolean
}

export async function getFeatureFlags(): Promise<FeatureFlags> {
  const { data } = await http.get<FeatureFlags>('/config/features')
  return data
}
