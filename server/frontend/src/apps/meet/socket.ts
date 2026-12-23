import { type Socket } from "socket.io-client";

import { createSiteSocket } from "@/realtime";

let socket: Socket | null = null;

export function initSocket(): Socket {
	// Polling first: engine.io opens only transports[0], and a WSS upgrade can
	// stall on mobile data while ordinary HTTPS still works.
	socket = createSiteSocket({ transports: ["polling", "websocket"] });
	return socket;
}

export function useSocket(): Socket | null {
	return socket;
}
