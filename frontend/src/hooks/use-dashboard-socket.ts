"use client";

import { useEffect, useRef, useState } from "react";

import { dashboardSocketUrl } from "@/services/scheduler";

type MonitorMessage = {
  type?: string;
  generated_at?: string;
  data_label?: string;
  live?: boolean;
  monitoring_active?: boolean;
};

export function useDashboardSocket(onUpdate: () => void) {
  const [connected, setConnected] = useState(false);
  const [lastMessage, setLastMessage] = useState<MonitorMessage | null>(null);
  const onUpdateRef = useRef(onUpdate);
  onUpdateRef.current = onUpdate;

  useEffect(() => {
    let closed = false;
    let socket: WebSocket | null = null;
    let retry: number | undefined;

    const connect = () => {
      socket = new WebSocket(dashboardSocketUrl());
      socket.onopen = () => {
        if (!closed) {
          setConnected(true);
        }
      };
      socket.onmessage = (event) => {
        try {
          const payload = JSON.parse(event.data) as MonitorMessage;
          setLastMessage(payload);
          if (payload.type === "monitor_update") {
            onUpdateRef.current();
          }
        } catch {
          // Ignore malformed frames and keep the socket open.
        }
      };
      socket.onclose = () => {
        setConnected(false);
        if (!closed) {
          retry = window.setTimeout(connect, 4000);
        }
      };
    };

    connect();
    return () => {
      closed = true;
      if (retry) {
        window.clearTimeout(retry);
      }
      socket?.close();
    };
  }, []);

  return { connected, lastMessage };
}
