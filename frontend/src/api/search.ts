import { http } from '@/api/http'
import type { SearchFragment, SearchRequest, SearchResponse } from '@/types/api'

export async function searchDocuments(
  body: SearchRequest,
): Promise<SearchResponse> {
  const { data } = await http.post<SearchResponse>('/search', body)
  return data
}

export type { SearchFragment }
