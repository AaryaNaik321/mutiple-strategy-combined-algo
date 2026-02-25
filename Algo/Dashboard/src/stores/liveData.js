import { defineStore } from 'pinia'
import { ref, reactive } from 'vue'

export const useLiveDataStore = defineStore('liveData', () => {
  // Live PNL data
  const globalPnl = ref(0)
  const trades = reactive(new Map()) // Map<tradeId, tradeData>

  // SSE connection state
  const sseConnected = ref(false)
  const sseReconnecting = ref(false)

  // Actions
  const updateGlobalPnl = (pnl) => {
    globalPnl.value = pnl
  }

  const updateTradePnl = (tradeData) => {
    const { trade_id, ce, pe, ce_ltp, pe_ltp, combined_ltp, pnl, ts } = tradeData

    if (!trades.has(trade_id)) {
      trades.set(trade_id, {
        id: trade_id,
        ceToken: ce || tradeData.ce_token,
        peToken: pe || tradeData.pe_token,
        ceLtp: 0,
        peLtp: 0,
        combinedLtp: 0,
        pnl: 0,
        status: 'ACTIVE',
        timestamp: null
      })
    }

    const trade = trades.get(trade_id)
    trade.ceLtp = ce_ltp || trade.ceLtp
    trade.peLtp = pe_ltp || trade.peLtp
    trade.combinedLtp = combined_ltp || (trade.ceLtp + trade.peLtp)
    trade.pnl = pnl || trade.pnl
    trade.timestamp = ts || trade.timestamp
  }

  const removeTrade = (tradeId) => {
    if (trades.has(tradeId)) {
      const trade = trades.get(tradeId)
      trade.status = 'EXITED'
    }
  }

  const clearAllTrades = () => {
    trades.clear()
    globalPnl.value = 0
  }

  const setSSEConnected = (connected) => {
    sseConnected.value = connected
    sseReconnecting.value = false
  }

  const setSSEReconnecting = (reconnecting) => {
    sseReconnecting.value = reconnecting
  }

  // Computed
  const activeTrades = () => {
    return Array.from(trades.values()).filter(trade => trade.status === 'ACTIVE')
  }

  const totalActiveTrades = () => {
    return activeTrades().length
  }

  return {
    // State
    globalPnl,
    trades,
    sseConnected,
    sseReconnecting,

    // Actions
    updateGlobalPnl,
    updateTradePnl,
    removeTrade,
    clearAllTrades,
    setSSEConnected,
    setSSEReconnecting,

    // Computed
    activeTrades,
    totalActiveTrades
  }
})