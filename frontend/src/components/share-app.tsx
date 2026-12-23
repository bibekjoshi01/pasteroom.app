"use client";

import { useShareState } from "@/hooks/use-share-state";
import { HomeScreen } from "./home-screen";
import { RoomView } from "./room-view";

/**
 * Server-rendered as the home screen, so crawlers and first paint get the real
 * headline and content.
 */
export default function ShareApp() {
  const state = useShareState();

  if (!state.room) {
    return (
      <HomeScreen
        now={state.now}
        remembered={state.remembered}
        continueRoom={state.continueRoom}
        forgetRoom={state.forgetRoom}
        roomExpiryMs={state.roomExpiryMs}
        linkedCode={state.linkedCode}
        notice={state.notice}
        dismissNotice={state.dismissNotice}
        createRoom={state.createRoom}
        joinRoom={state.joinRoom}
      />
    );
  }
  return <RoomView state={state} room={state.room} />;
}
