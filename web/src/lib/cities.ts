export type Place = { name: string; lat: number; lon: number }

export const cities: Place[] = (
  [
    ["Asunción, Paraguay", -25.26, -57.58], ["Atlanta, United States", 33.75, -84.39], ["Austin, United States", 30.27, -97.74],
    ["Barranquilla, Colombia", 10.97, -74.8], ["Belém, Brazil", -1.46, -48.5], ["Belo Horizonte, Brazil", -19.92, -43.94],
    ["Bogotá, Colombia", 4.71, -74.07], ["Boston, United States", 42.36, -71.06], ["Brasília, Brazil", -15.79, -47.88],
    ["Buenos Aires, Argentina", -34.6, -58.38], ["Calgary, Canada", 51.05, -114.07], ["Cancún, Mexico", 21.16, -86.85],
    ["Caracas, Venezuela", 10.48, -66.9], ["Chicago, United States", 41.88, -87.63], ["Córdoba, Argentina", -31.42, -64.18],
    ["Cuiabá, Brazil", -15.6, -56.1], ["Dallas, United States", 32.78, -96.8], ["Denver, United States", 39.74, -104.99],
    ["Edmonton, Canada", 53.55, -113.49], ["Fortaleza, Brazil", -3.73, -38.53], ["Guadalajara, Mexico", 20.67, -103.35],
    ["Guatemala City, Guatemala", 14.63, -90.51], ["Halifax, Canada", 44.65, -63.57], ["Havana, Cuba", 23.11, -82.37],
    ["Houston, United States", 29.76, -95.37], ["Kingston, Jamaica", 17.97, -76.79], ["La Paz, Bolivia", -16.49, -68.12],
    ["Lima, Peru", -12.05, -77.04], ["Los Angeles, United States", 34.05, -118.24], ["Manaus, Brazil", -3.12, -60.02],
    ["Maracaibo, Venezuela", 10.65, -71.65], ["Medellín, Colombia", 6.24, -75.58], ["Mexico City, Mexico", 19.43, -99.13],
    ["Miami, United States", 25.76, -80.19], ["Minneapolis, United States", 44.98, -93.27], ["Montevideo, Uruguay", -34.9, -56.16],
    ["Montreal, Canada", 45.5, -73.57], ["Nashville, United States", 36.16, -86.78], ["New Orleans, United States", 29.95, -90.07],
    ["New York, United States", 40.71, -74.01], ["Oklahoma City, United States", 35.47, -97.52], ["Ottawa, Canada", 45.42, -75.7],
    ["Panama City, Panama", 8.98, -79.52], ["Phoenix, United States", 33.45, -112.07], ["Porto Alegre, Brazil", -30.03, -51.23],
    ["Quebec City, Canada", 46.81, -71.21], ["Quito, Ecuador", -0.18, -78.47], ["Recife, Brazil", -8.05, -34.88],
    ["Regina, Canada", 50.45, -104.62], ["Rio de Janeiro, Brazil", -22.91, -43.17], ["Salvador, Brazil", -12.97, -38.5],
    ["San José, Costa Rica", 9.93, -84.08], ["San Juan, Puerto Rico", 18.47, -66.11], ["Santa Cruz, Bolivia", -17.78, -63.18],
    ["Santiago, Chile", -33.45, -70.67], ["Santo Domingo, Dominican Republic", 18.49, -69.93], ["São Paulo, Brazil", -23.55, -46.63],
    ["Seattle, United States", 47.61, -122.33], ["St. Louis, United States", 38.63, -90.2], ["Tampa, United States", 27.95, -82.46],
    ["Toronto, Canada", 43.65, -79.38], ["Vancouver, Canada", 49.28, -123.12], ["Washington, United States", 38.91, -77.04],
    ["Winnipeg, Canada", 49.9, -97.14],
  ] as [string, number, number][]
).map(([name, lat, lon]) => ({ name, lat, lon }))
