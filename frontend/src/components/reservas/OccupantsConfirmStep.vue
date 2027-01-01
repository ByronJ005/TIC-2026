<script setup lang="ts">
import {
  AlertCircle,
  Armchair,
  ArrowLeft,
  Bus,
  CheckCircle2,
  FileCheck2,
  Info,
  Loader2,
  User,
  Users,
} from '@lucide/vue'
import { Button } from '@/components/ui/button'
import ReservationReceiptCard from '@/components/reservas/ReservationReceiptCard.vue'
import { buildFareKey, useReservationBooking } from '@/composables/useReservationBooking'
import {
  DOCUMENTATION_REQUIRED_NOTICE,
  formatDurationMinutes,
  formatEcuadorTime,
  formatTarifa,
  TERMINAL_FEE_EXCLUDED_NOTICE,
} from '@/lib/reservas-validators'

const {
  selectedTripForSeats,
  tripFares,
  isLoadingTripFares,
  tripFaresError,
  isSubmittingReservation,
  reservationSubmitError,
  conflictingSeatNumbers,
  lastCreatedReservation,
  holderEmail,
  holderPhone,
  passengerForms,
  formErrors,
  globalFormError,
  useProfileAutofill,
  totalAmount,
  anyPassengerRequiresVerification,
  completedFormsCount,
  getSelectedFareOption,
  getPassengerTicketPrice,
  submit,
  backToSeatMap,
  goToHistoryTab,
} = useReservationBooking()
</script>

<template>
  <section class="space-y-5" aria-label="Ocupantes y confirmación de reserva">
    <!-- Immediate post-reservation receipt (RF-26) -->
    <ReservationReceiptCard
      v-if="lastCreatedReservation"
      :reservation="lastCreatedReservation"
      @view-seat-map="backToSeatMap"
      @view-history="goToHistoryTab"
    />

    <template v-else>
      <!-- Top Trip & Assigned Seats Summary Card -->
      <div
        v-if="selectedTripForSeats"
        class="grid grid-cols-1 items-center gap-5 rounded-2xl border border-border bg-card p-5 lg:grid-cols-12"
      >
        <div class="space-y-4 lg:col-span-8">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div class="flex items-center gap-3">
              <span
                class="flex h-10 w-10 items-center justify-center rounded-xl bg-primary text-primary-foreground"
              >
                <Bus class="h-5 w-5" />
              </span>
              <div>
                <p class="text-[11px] font-semibold uppercase text-muted-foreground">Cooperativa</p>
                <p class="text-sm font-bold text-foreground">
                  {{ selectedTripForSeats.cooperativa_name }}
                </p>
              </div>
            </div>
            <span
              class="rounded-full border border-border bg-muted/40 px-3 py-1 text-xs font-semibold text-foreground tabular-nums"
            >
              Unidad #{{ selectedTripForSeats.bus_number }}
            </span>
          </div>

          <div class="flex items-center gap-4">
            <div>
              <p class="text-[11px] font-semibold uppercase text-muted-foreground">Origen</p>
              <p class="text-lg font-bold text-foreground">{{ selectedTripForSeats.origin_name }}</p>
              <p class="text-xs font-semibold text-muted-foreground tabular-nums">
                {{ formatEcuadorTime(selectedTripForSeats.departure_at) }}
              </p>
            </div>
            <div class="flex flex-1 flex-col items-center gap-1">
              <span class="text-xs text-muted-foreground tabular-nums">
                {{ formatDurationMinutes(selectedTripForSeats.estimated_time_minutes) }} aprox.
              </span>
              <div class="flex w-full items-center gap-1">
                <span class="h-2.5 w-2.5 rounded-full bg-primary" />
                <span class="h-0.5 flex-1 bg-border" />
                <span class="h-2.5 w-2.5 rounded-full bg-accent" />
              </div>
              <span class="text-xs text-muted-foreground tabular-nums">
                {{ selectedTripForSeats.distance_km }} Km
              </span>
            </div>
            <div class="text-right">
              <p class="text-[11px] font-semibold uppercase text-muted-foreground">Destino</p>
              <p class="text-lg font-bold text-foreground">
                {{ selectedTripForSeats.destination_name }}
              </p>
              <p class="text-xs font-semibold text-muted-foreground tabular-nums">
                {{ formatEcuadorTime(selectedTripForSeats.estimated_arrival_at) }}
              </p>
            </div>
          </div>
        </div>

        <div class="space-y-3 border-t border-border pt-4 lg:col-span-4 lg:border-t-0 lg:border-l lg:pt-0 lg:pl-5">
          <div class="flex items-center justify-between">
            <span class="text-xs font-semibold uppercase text-muted-foreground">
              Asientos asignados
            </span>
            <span class="rounded-full bg-primary/15 px-2.5 py-0.5 text-xs font-semibold text-primary tabular-nums">
              {{ passengerForms.length }} {{ passengerForms.length === 1 ? 'Lugar' : 'Lugares' }}
            </span>
          </div>
          <div class="flex flex-wrap gap-1.5">
            <span
              v-for="entry in passengerForms"
              :key="entry.seat_number"
              class="inline-flex items-center gap-1 rounded-lg border border-border bg-muted/40 px-2.5 py-1 text-xs font-semibold text-foreground tabular-nums"
            >
              <Armchair class="h-3.5 w-3.5 text-primary" aria-hidden="true" />
              <span>Asiento {{ entry.seat_number }}</span>
            </span>
          </div>
          <div class="flex items-center justify-between border-t border-border pt-2.5">
            <span class="text-sm font-semibold text-foreground">Subtotal estimado</span>
            <span class="text-xl font-bold text-primary tabular-nums">
              {{ formatTarifa(totalAmount) }}
            </span>
          </div>
        </div>
      </div>

      <!-- Loading fares -->
      <div
        v-if="isLoadingTripFares"
        role="status"
        class="flex items-center justify-center gap-2 py-10 text-sm text-muted-foreground"
      >
        <Loader2 class="h-5 w-5 animate-spin" />
        <span>Cargando tarifas disponibles del turno…</span>
      </div>

      <div
        v-else-if="tripFaresError"
        role="alert"
        class="flex items-center gap-2 rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive"
      >
        <AlertCircle class="h-4 w-4 shrink-0" />
        <span>{{ tripFaresError }}</span>
      </div>

      <!-- Two-Column Passenger Forms + Final Summary -->
      <form
        v-else
        class="grid grid-cols-1 items-start gap-5 lg:grid-cols-12"
        novalidate
        @submit.prevent="submit"
      >
        <!-- Left: Passenger Forms -->
        <div class="space-y-4 lg:col-span-8">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 class="text-base font-bold text-foreground">Datos de Pasajeros</h2>
              <p class="text-xs text-muted-foreground">
                Requeridos por la Agencia Nacional de Tránsito (ANT).
              </p>
            </div>
            <span
              class="rounded-full border border-border bg-card px-3 py-1 text-xs font-semibold text-muted-foreground tabular-nums"
            >
              {{ completedFormsCount }} de {{ passengerForms.length }} completos
            </span>
          </div>

          <div
            v-if="globalFormError"
            role="alert"
            data-test="reservation-global-error"
            class="flex items-start gap-2 rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive"
          >
            <AlertCircle class="mt-0.5 h-4 w-4 shrink-0" />
            <span>{{ globalFormError }}</span>
          </div>

          <div
            v-if="reservationSubmitError"
            role="alert"
            data-test="reservation-submit-error"
            class="space-y-2 rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive"
          >
            <div class="flex items-start gap-2">
              <AlertCircle class="mt-0.5 h-4 w-4 shrink-0" />
              <span>{{ reservationSubmitError }}</span>
            </div>
            <p v-if="conflictingSeatNumbers.length > 0" class="text-xs font-semibold">
              Asientos en conflicto: {{ conflictingSeatNumbers.join(', ') }}.
              Regresa al croquis para ajustar tu selección.
            </p>
          </div>

          <article
            v-for="(entry, idx) in passengerForms"
            :key="entry.seat_number"
            :data-test="`passenger-form-seat-${entry.seat_number}`"
            class="space-y-4 rounded-2xl border border-border bg-card p-5"
          >
            <div class="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-3">
              <div class="flex items-center gap-2.5">
                <span
                  class="flex h-8 w-8 items-center justify-center rounded-lg bg-primary/15 text-primary"
                >
                  <User v-if="entry.is_holder" class="h-4 w-4" />
                  <Users v-else class="h-4 w-4" />
                </span>
                <div>
                  <h3 class="text-sm font-bold text-foreground">
                    {{ entry.is_holder ? 'Pasajero 1 (Titular de la reserva)' : `Pasajero ${idx + 1} (Acompañante)` }}
                  </h3>
                  <p class="text-xs text-muted-foreground tabular-nums">
                    Asiento #{{ entry.seat_number }}
                  </p>
                </div>
              </div>

              <label
                v-if="entry.is_holder"
                class="inline-flex items-center gap-2 rounded-lg border border-border bg-muted/30 px-3 py-1.5 text-xs font-medium text-foreground cursor-pointer"
              >
                <input
                  v-model="useProfileAutofill"
                  type="checkbox"
                  data-test="holder-autofill-checkbox"
                  class="h-3.5 w-3.5 rounded border-border accent-primary"
                />
                <span>Usar datos de mi perfil</span>
              </label>
            </div>

            <div class="grid grid-cols-1 gap-3.5 sm:grid-cols-2">
              <label class="space-y-1">
                <span class="text-xs font-semibold text-foreground">Nombres *</span>
                <input
                  v-model="entry.first_name"
                  type="text"
                  :data-test="`passenger-first-name-${entry.seat_number}`"
                  maxlength="50"
                  placeholder="Ej. Sofía"
                  class="w-full rounded-xl border border-border bg-background px-3 py-2 text-sm text-foreground focus:border-primary focus:outline-none"
                />
                <span v-if="formErrors[entry.seat_number]?.first_name" class="text-xs text-destructive">
                  {{ formErrors[entry.seat_number]?.first_name }}
                </span>
              </label>

              <label class="space-y-1">
                <span class="text-xs font-semibold text-foreground">Apellidos *</span>
                <input
                  v-model="entry.last_name"
                  type="text"
                  :data-test="`passenger-last-name-${entry.seat_number}`"
                  maxlength="50"
                  placeholder="Ej. Jiménez"
                  class="w-full rounded-xl border border-border bg-background px-3 py-2 text-sm text-foreground focus:border-primary focus:outline-none"
                />
                <span v-if="formErrors[entry.seat_number]?.last_name" class="text-xs text-destructive">
                  {{ formErrors[entry.seat_number]?.last_name }}
                </span>
              </label>

              <label class="space-y-1">
                <span class="text-xs font-semibold text-foreground">Tipo de documento *</span>
                <select
                  v-model="entry.document_type"
                  :data-test="`passenger-doc-type-${entry.seat_number}`"
                  class="w-full rounded-xl border border-border bg-background px-3 py-2 text-sm text-foreground focus:border-primary focus:outline-none"
                >
                  <option value="CEDULA">Cédula de identidad</option>
                  <option value="PASAPORTE">Pasaporte</option>
                </select>
              </label>

              <label class="space-y-1">
                <span class="text-xs font-semibold text-foreground">
                  {{ entry.document_type === 'CEDULA' ? 'Número de cédula *' : 'Número de pasaporte *' }}
                </span>
                <input
                  v-model="entry.document_number"
                  type="text"
                  :data-test="`passenger-doc-number-${entry.seat_number}`"
                  :maxlength="entry.document_type === 'CEDULA' ? 10 : 20"
                  :placeholder="entry.document_type === 'CEDULA' ? '10 dígitos' : 'Alfanumérico (6-20)'"
                  class="w-full rounded-xl border border-border bg-background px-3 py-2 text-sm text-foreground tabular-nums focus:border-primary focus:outline-none"
                />
                <span
                  v-if="formErrors[entry.seat_number]?.document_number"
                  :data-test="`passenger-doc-error-${entry.seat_number}`"
                  class="text-xs text-destructive"
                >
                  {{ formErrors[entry.seat_number]?.document_number }}
                </span>
              </label>

              <!-- Contact fields only for holder -->
              <template v-if="entry.is_holder">
                <label class="space-y-1">
                  <span class="text-xs font-semibold text-foreground">Correo electrónico *</span>
                  <input
                    v-model="holderEmail"
                    type="email"
                    data-test="holder-email-input"
                    placeholder="correo@ejemplo.com"
                    class="w-full rounded-xl border border-border bg-background px-3 py-2 text-sm text-foreground focus:border-primary focus:outline-none"
                  />
                  <span v-if="formErrors[entry.seat_number]?.holder_email" class="text-xs text-destructive">
                    {{ formErrors[entry.seat_number]?.holder_email }}
                  </span>
                </label>

                <label class="space-y-1">
                  <span class="text-xs font-semibold text-foreground">Celular de contacto *</span>
                  <input
                    v-model="holderPhone"
                    type="tel"
                    data-test="holder-phone-input"
                    maxlength="10"
                    placeholder="09XXXXXXXX (10 dígitos)"
                    class="w-full rounded-xl border border-border bg-background px-3 py-2 text-sm text-foreground tabular-nums focus:border-primary focus:outline-none"
                  />
                  <span
                    v-if="formErrors[entry.seat_number]?.holder_phone"
                    data-test="holder-phone-error"
                    class="text-xs text-destructive"
                  >
                    {{ formErrors[entry.seat_number]?.holder_phone }}
                  </span>
                </label>
              </template>

              <!-- Fare selector -->
              <label class="space-y-1 sm:col-span-2">
                <span class="text-xs font-semibold text-foreground">Tarifa aplicable *</span>
                <select
                  v-model="entry.fare_key"
                  :data-test="`passenger-fare-select-${entry.seat_number}`"
                  class="w-full rounded-xl border border-border bg-background px-3 py-2 text-sm text-foreground focus:border-primary focus:outline-none"
                >
                  <option
                    v-for="opt in tripFares?.options ?? []"
                    :key="buildFareKey(opt.fare_source, opt.fare_id)"
                    :value="buildFareKey(opt.fare_source, opt.fare_id)"
                  >
                    {{ opt.name }}
                    <template v-if="Number(opt.discount_percentage) > 0">
                      (-{{ Number(opt.discount_percentage) }}%)
                    </template>
                    — {{ formatTarifa(opt.final_price) }}
                  </option>
                </select>
              </label>
            </div>

            <!-- Documentation notice when selected fare requires verification -->
            <div
              v-if="getSelectedFareOption(entry)?.requires_verification"
              :data-test="`fare-verification-notice-${entry.seat_number}`"
              class="flex items-start gap-2 rounded-xl border border-accent bg-accent/20 p-3 text-xs text-foreground"
            >
              <FileCheck2 class="mt-0.5 h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
              <div class="space-y-0.5">
                <p class="font-semibold">Documentación requerida en ventanilla</p>
                <p class="text-muted-foreground">
                  {{ tripFares?.documentation_notice || DOCUMENTATION_REQUIRED_NOTICE }}
                </p>
                <p
                  v-if="getSelectedFareOption(entry)?.conditions"
                  class="font-medium text-foreground"
                >
                  Condiciones: {{ getSelectedFareOption(entry)?.conditions }}
                </p>
              </div>
            </div>
          </article>
        </div>

        <!-- Right: Final Price Summary -->
        <aside class="space-y-4 rounded-2xl border border-border bg-card p-5 lg:col-span-4">
          <div class="flex items-center justify-between">
            <h2 class="text-base font-bold text-foreground">Resumen Final</h2>
            <span class="rounded-full bg-muted px-2.5 py-0.5 text-xs font-semibold text-muted-foreground">
              Paso 3 de 3
            </span>
          </div>

          <div class="space-y-2 border-b border-border pb-3 text-sm">
            <div
              v-for="entry in passengerForms"
              :key="`sum-${entry.seat_number}`"
              class="flex items-center justify-between gap-2 text-xs"
            >
              <div class="min-w-0">
                <p class="truncate font-semibold text-foreground">
                  Asiento {{ entry.seat_number }} · {{ getSelectedFareOption(entry)?.name || 'Tarifa Regular' }}
                </p>
                <p v-if="entry.first_name || entry.last_name" class="truncate text-muted-foreground">
                  {{ entry.first_name }} {{ entry.last_name }}
                </p>
              </div>
              <span class="shrink-0 font-bold text-foreground tabular-nums">
                {{ formatTarifa(getPassengerTicketPrice(entry)) }}
              </span>
            </div>
          </div>

          <div class="space-y-2.5 rounded-xl bg-muted/40 p-4">
            <div class="flex items-center justify-between">
              <span class="text-sm font-bold text-foreground">Total a pagar en ventanilla</span>
              <span data-test="reservation-total-amount" class="text-xl font-bold text-primary tabular-nums">
                {{ formatTarifa(totalAmount) }}
              </span>
            </div>
            <div
              data-test="terminal-fee-notice"
              class="flex items-start gap-2 text-xs text-muted-foreground"
            >
              <Info class="mt-0.5 h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
              <p>{{ tripFares?.terminal_fee_notice || TERMINAL_FEE_EXCLUDED_NOTICE }}</p>
            </div>
            <div
              v-if="anyPassengerRequiresVerification"
              class="flex items-start gap-2 text-xs text-foreground"
            >
              <FileCheck2 class="mt-0.5 h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
              <p>Recuerda presentar los documentos de respaldo de las tarifas preferenciales en ventanilla.</p>
            </div>
          </div>

          <div class="space-y-2 pt-1">
            <Button
              type="submit"
              data-test="register-reservation-btn"
              class="w-full gap-2 rounded-xl cursor-pointer"
              :disabled="isSubmittingReservation || passengerForms.length === 0"
            >
              <Loader2 v-if="isSubmittingReservation" class="h-4 w-4 animate-spin" />
              <CheckCircle2 v-else class="h-4 w-4" />
              <span>{{ isSubmittingReservation ? 'Registrando reserva…' : 'Registrar reserva' }}</span>
            </Button>

            <Button
              type="button"
              variant="outline"
              data-test="modify-seats-btn"
              class="w-full gap-1.5 rounded-xl cursor-pointer"
              :disabled="isSubmittingReservation"
              @click="backToSeatMap"
            >
              <ArrowLeft class="h-4 w-4" />
              <span>Modificar asientos en croquis</span>
            </Button>
          </div>
        </aside>
      </form>
    </template>
  </section>
</template>
