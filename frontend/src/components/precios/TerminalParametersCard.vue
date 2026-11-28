<script setup lang="ts">
import { ExternalLink, Info, Landmark, ShieldCheck } from '@lucide/vue'
import { formatUsdPrice } from '@/lib/pricing-validators'
import type { NationalFare, TerminalFee } from '@/services/parametros.service'

defineProps<{
  nationalFares: NationalFare[]
  terminalFees: TerminalFee[]
}>()

function formatPercent(val: string | number): string {
  const num = Number(val)
  if (!Number.isFinite(num)) return `-${val}%`
  return num % 1 === 0 ? `-${num}%` : `-${num.toFixed(2)}%`
}
</script>

<template>
  <section
    class="rounded-2xl border border-border bg-card p-5 shadow-xs space-y-5"
    data-test="terminal-parameters-card"
  >
    <div class="flex items-start justify-between gap-4 border-b border-border pb-4">
      <div class="flex items-start gap-3">
        <div class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary">
          <Landmark class="w-5 h-5" />
        </div>
        <div>
          <div class="flex flex-wrap items-center gap-2">
            <h2 class="text-base font-bold text-foreground">
              Parámetros Tarifarios Nacionales y Tasa del Terminal
            </h2>
            <span
              class="inline-flex items-center gap-1 rounded-full border border-border bg-muted px-2.5 py-0.5 text-xs font-medium text-muted-foreground"
            >
              Solo lectura normativa
            </span>
          </div>
          <p class="text-xs text-muted-foreground mt-0.5">
            Valores establecidos por ley nacional y ordenanza municipal vigente; no son editables desde la aplicación.
          </p>
        </div>
      </div>
    </div>

    <div class="grid grid-cols-1 lg:grid-cols-2 gap-5">
      <!-- National Preferential Fares -->
      <div class="rounded-xl border border-border bg-background/60 p-4 space-y-3">
        <div class="flex items-center gap-2">
          <ShieldCheck class="w-4 h-4 text-primary shrink-0" />
          <h3 class="text-sm font-semibold text-foreground">
            Tarifas Preferenciales Nacionales (Exoneración 50%)
          </h3>
        </div>

        <div class="overflow-x-auto">
          <table class="w-full text-sm text-left" data-test="national-fares-table">
            <thead>
              <tr class="border-b border-border text-xs text-muted-foreground">
                <th class="py-2 pr-3 font-medium">Grupo prioritario</th>
                <th class="py-2 px-3 font-medium text-right">Descuento</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-border">
              <tr v-for="fare in nationalFares" :key="fare.code">
                <td class="py-2 pr-3 font-medium text-foreground">{{ fare.name }}</td>
                <td class="py-2 px-3 text-right">
                  <span
                    class="inline-flex items-center rounded-full bg-primary/10 px-2.5 py-0.5 text-xs font-semibold text-primary"
                  >
                    {{ formatPercent(fare.discount_percentage) }}
                  </span>
                </td>
              </tr>
              <tr v-if="nationalFares.length === 0">
                <td colspan="2" class="py-3 text-center text-xs text-muted-foreground">
                  Sin parámetros cargados
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <div v-if="nationalFares[0]" class="pt-1 text-xs text-muted-foreground space-y-1">
          <p>{{ nationalFares[0].legal_basis }}.</p>
          <div class="flex flex-wrap items-center gap-3">
            <a
              v-if="nationalFares[0].legal_url"
              :href="nationalFares[0].legal_url"
              target="_blank"
              rel="noopener noreferrer"
              class="inline-flex items-center gap-1 text-primary hover:underline font-medium"
            >
              <span>Reglamento, art. 46</span>
              <ExternalLink class="w-3 h-3" />
            </a>
            <a
              v-if="nationalFares[0].secondary_legal_url"
              :href="nationalFares[0].secondary_legal_url"
              target="_blank"
              rel="noopener noreferrer"
              class="inline-flex items-center gap-1 text-primary hover:underline font-medium"
            >
              <span>LOTTTSV, art. 48</span>
              <ExternalLink class="w-3 h-3" />
            </a>
          </div>
        </div>
      </div>

      <!-- Terminal Boarding Fee -->
      <div class="rounded-xl border border-border bg-background/60 p-4 space-y-3">
        <div class="flex items-center gap-2">
          <Info class="w-4 h-4 text-primary shrink-0" />
          <h3 class="text-sm font-semibold text-foreground">
            Tasa de Uso del Terminal Terrestre Reina de El Cisne de Loja
          </h3>
        </div>

        <div class="overflow-x-auto">
          <table class="w-full text-sm text-left" data-test="terminal-fees-table">
            <thead>
              <tr class="border-b border-border text-xs text-muted-foreground">
                <th class="py-2 pr-3 font-medium">Categoría de pasajero</th>
                <th class="py-2 px-3 font-medium text-right">Valor</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-border">
              <tr v-for="fee in terminalFees" :key="fee.code">
                <td class="py-2 pr-3 font-medium text-foreground">{{ fee.passenger_group }}</td>
                <td class="py-2 px-3 text-right">
                  <span
                    class="inline-flex items-center rounded-full bg-secondary px-2.5 py-0.5 text-xs font-semibold text-secondary-foreground border border-border"
                  >
                    {{ formatUsdPrice(fee.amount) }}
                  </span>
                </td>
              </tr>
              <tr v-if="terminalFees.length === 0">
                <td colspan="2" class="py-3 text-center text-xs text-muted-foreground">
                  Sin tasas cargadas
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <div v-if="terminalFees[0]" class="pt-1 text-xs text-muted-foreground space-y-1.5">
          <p v-if="terminalFees[0].notes">{{ terminalFees[0].notes }}</p>
          <div class="flex flex-wrap items-center gap-2">
            <span>{{ terminalFees[0].legal_basis }}.</span>
            <a
              v-if="terminalFees[0].legal_url"
              :href="terminalFees[0].legal_url"
              target="_blank"
              rel="noopener noreferrer"
              class="inline-flex items-center gap-1 text-primary hover:underline font-medium"
            >
              <span>Ordenanza 0017-2020, art. 42</span>
              <ExternalLink class="w-3 h-3" />
            </a>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>
