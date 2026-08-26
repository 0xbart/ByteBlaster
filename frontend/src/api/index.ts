// Typed API client — single source of truth for backend calls.
// `schema.d.ts` is regenerated from the backend's OpenAPI spec
// (see `npm run generate:client` or the frontend Dockerfile).

import createClient from "openapi-fetch";
import type { paths, components } from "./schema";

export const api = createClient<paths>({ baseUrl: "" });

export type UserOut = components["schemas"]["UserOut"];
export type MeOut = components["schemas"]["MeOut"];
export type SoundOut = components["schemas"]["SoundOut"];
export type PlayOut = components["schemas"]["PlayOut"];
export type CategoryOut = components["schemas"]["CategoryOut"];
export type TagOut = components["schemas"]["TagOut"];
export type SoundStatOut = components["schemas"]["SoundStatOut"];
export type UserStatOut = components["schemas"]["UserStatOut"];
export type CategoryStatOut = components["schemas"]["CategoryStatOut"];
export type OverviewStatOut = components["schemas"]["OverviewStatOut"];
export type MeStatsOut = components["schemas"]["MeStatsOut"];
export type ExploreResult = components["schemas"]["ExploreResult"];
export type ExploreSearchOut = components["schemas"]["ExploreSearchOut"];
export type LocalSound = components["schemas"]["LocalSound"];
export type LocalCategory = components["schemas"]["LocalCategory"];
export type LocalSoundsOut = components["schemas"]["LocalSoundsOut"];
export type LocalImportIn = components["schemas"]["LocalImportIn"];
export type YoutubeFetchIn = components["schemas"]["YoutubeFetchIn"];
export type YoutubeFetchOut = components["schemas"]["YoutubeFetchOut"];
export type EditorTrimIn = components["schemas"]["EditorTrimIn"];
export type BadgeDefOut = components["schemas"]["BadgeDefOut"];
export type UserBadgeOut = components["schemas"]["UserBadgeOut"];
export type MemberOut = components["schemas"]["MemberOut"];
export type BadgeProgressOut = components["schemas"]["BadgeProgressOut"];
export type MeBadgesOut = components["schemas"]["MeBadgesOut"];
export type EventSoundOut = components["schemas"]["EventSoundOut"];
export type UserMuteOut = components["schemas"]["UserMuteOut"];
export type TtsVoiceOut = components["schemas"]["TtsVoiceOut"];
export type TtsVoicesOut = components["schemas"]["TtsVoicesOut"];
export type TtsSpeakOut = components["schemas"]["TtsSpeakOut"];
export type RoomOut = components["schemas"]["RoomOut"];
export type RoomMembershipOut = components["schemas"]["RoomMembershipOut"];
export type RoomMemberOut = components["schemas"]["RoomMemberOut"];
// RoomMembershipOut.role is a plain `str` on the backend (it always holds one
// of these four values, but isn't typed as a literal there); RoomRoleSetIn.role
// is the Literal-typed source of truth to pull the union from.
export type RoomRole = components["schemas"]["RoomRoleSetIn"]["role"];
