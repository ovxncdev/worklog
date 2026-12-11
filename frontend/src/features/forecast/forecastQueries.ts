import { useQuery } from '@tanstack/react-query'

import { browserTimeZone } from '../../lib/dates'
import { queryKeys } from '../../lib/queryClient'
import { fetchForecast } from './forecastApi'

export function useForecast() {
  return useQuery({
    queryKey: [...queryKeys.forecast, browserTimeZone()],
    queryFn: fetchForecast,
  })
}
