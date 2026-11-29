export type Role = 'landlord' | 'client'

export interface User {
  id: number
  username: string
  email: string
  role: Role
  phone: string
  newsletter: boolean
  language: 'en' | 'fr' | 'ar'
  theme: 'dark' | 'light'
  latitude: number | string | null
  longitude: number | string | null
  avatar: string | null
}

export interface NearbyUser {
  id: number
  username: string
  role: Role
  latitude: number
  longitude: number
  avatar: string | null
  distance_km: number
}

export interface ConversationParticipant {
  id: number
  username: string
  avatar: string | null
}

export interface Conversation {
  id: number
  title: string
  request_message: string
  status: 'pending' | 'accepted' | 'declined'
  unread_count: number
  participants: number[]
  participant_profiles: ConversationParticipant[]
  last_message: Message | null
  created_by: number
  created_at: string
}

export interface Message {
  id: number
  conversation: number
  sender: number
  content: string
  image: string | null
  created_at: string
}

export interface Listing {
  id: number
  title: string
  city: string
  rooms: number
  area: number
  price: number
  tour: boolean
  gradient: string
  lat: number
  lng: number
}

export interface BuildingPhoto {
  id: number
  original_name: string
  url: string | null
  room_category: string
  room_confidence: number | null
  brightness: number | null
  quality_score: number | null
  quality_warnings: string[]
}

export interface Building {
  id: number
  title: string
  description: string
  address: string
  latitude: number | string
  longitude: number | string
  photos: BuildingPhoto[]
  cover_photo: BuildingPhoto | null
}

export interface SimilarHomeResult {
  similarity_score: number
  matched_photo: BuildingPhoto
  building: Building
}

export interface SimilarHomesResponse {
  results: SimilarHomeResult[]
}

export interface AssistantChatMessage {
  role: 'user' | 'assistant'
  content: string
}

export type AssistantMessageStatus = 'pending' | 'complete' | 'failed'

export interface AssistantRecommendation {
  id: number
  title: string
  address: string
  description: string
  room_categories: string[]
  room_counts: Record<string, number>
  latitude: string | null
  longitude: string | null
}

export interface AssistantConversationMessage extends AssistantChatMessage {
  id: number
  status: AssistantMessageStatus
  recommendations?: AssistantRecommendation[]
  created_at: string
}

export interface AssistantConversationSummary {
  id: number
  title: string
  created_at: string
  updated_at: string
  last_message: AssistantConversationMessage | null
}

export interface AssistantConversationTurn {
  conversation: AssistantConversationSummary
  messages: AssistantConversationMessage[]
}

export interface RoomDescriptionResponse {
  room_category: string
  room_confidence: number
  visual_caption: string
  description: string
  requires_review: boolean
}