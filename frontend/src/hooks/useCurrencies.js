import { api } from '../services/api.js'
import { useApi } from './useApi.js'

// The currency list rarely changes, so it is fetched once per page load and
// shared by every component that needs it.
let currenciesRequest = null

function loadCurrencies() {
  if (!currenciesRequest) {
    currenciesRequest = api.getCurrencies().catch((error) => {
      currenciesRequest = null // allow a retry after a failure
      throw error
    })
  }
  return currenciesRequest
}

/** { data: [{currency_code, currency_name, symbol}], error, loading, reload } */
export function useCurrencies() {
  return useApi(() => loadCurrencies(), [])
}
