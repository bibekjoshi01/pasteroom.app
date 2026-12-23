"use client";

import { useShareState } from "@/hooks/use-share-state";
import { HomeScreen } from "./home-screen";
import { RoomView } from "./room-view";

export default function ShareApp() {
  const state = useShareState();

  if (!state.room) {
    return (
      <HomeScreen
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
