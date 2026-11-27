import { useEffect, useRef } from 'react'
import api from '../utils/api'
import useAppStore from '../store/useAppStore'

export function useWebSocket() {
  const { setSnapshot, setWsConnected, token } = useAppStore()
  const wsRef = useRef(null)
  const reconnectRef = useRef(null)
  const pollRef = useRef(null)

  useEffect(() => {
    if (!token) return
    let cancelled = false

    const fetchSnapshot = async () => {
      try {
        const res = await api.get('/dashboard/snapshot')
        if (!cancelled && res?.data) {
          setSnapshot(res.data)
          setWsConnected(true)
        }
      } catch (e) {
        if (!cancelled) setWsConnected(false)
      }
    }

    // Immediately load initial snapshot over HTTP (essential for serverless environments)
    fetchSnapshot()

    const isLocal =
      window.location.hostname === 'localhost' ||
      window.location.hostname === '127.0.0.1'

    const startPolling = () => {
      if (pollRef.current) return
      pollRef.current = setInterval(fetchSnapshot, 15000)
    }

    const connectWS = () => {
      if (!isLocal || cancelled) {
        startPolling()
        return
      }

      const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
      const ws = new WebSocket(`${protocol}//${window.location.host}/ws/live`)
      wsRef.current = ws

      ws.onopen = () => {
        setWsConnected(true)
        if (pollRef.current) {
          clearInterval(pollRef.current)
          pollRef.current = null
        }
        const ping = setInterval(() => {
          if (ws.readyState === WebSocket.OPEN) ws.send('ping')
        }, 25000)
        ws._pingInterval = ping
      }

      ws.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data)
          if (msg.type === 'INITIAL' || msg.type === 'UPDATE') {
            setSnapshot(msg.data)
          }
        } catch (e) {}
      }

      ws.onclose = () => {
        clearInterval(ws._pingInterval)
        if (!cancelled) {
          startPolling()
          reconnectRef.current = setTimeout(connectWS, 10000)
        }
      }

      ws.onerror = () => ws.close()
    }

    connectWS()

    return () => {
      cancelled = true
      clearTimeout(reconnectRef.current)
      clearInterval(pollRef.current)
      if (wsRef.current) wsRef.current.close()
    }
  }, [token])
}
