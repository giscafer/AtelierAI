// contexts/WebSocketContext.js
"use client";
import React, {createContext, useContext} from "react";
import useWebSocket, {ReadyState} from "react-use-websocket";

const WS_URL =
  import.meta.env.VITE_WS_URL ??
  `${window.location.protocol === 'https:' ? 'wss' : 'ws'}://${window.location.host}/api/ws`;
const WebSocketContext = createContext(null);

export const WebSocketProvider = ({children}) => {
    const {
        sendJsonMessage,
        lastJsonMessage,
        readyState,
    } = useWebSocket(WS_URL, {
        share: true, // important: share connection across components
        shouldReconnect: () => true,
    });

    return (
        <WebSocketContext.Provider value={{sendJsonMessage, lastJsonMessage, readyState}}>
            {children}
        </WebSocketContext.Provider>
    );
};

export const useWebSocketContext = () => useContext(WebSocketContext);
