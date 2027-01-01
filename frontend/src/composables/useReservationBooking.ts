import { computed, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { validateDocument, validateEmail, validateName } from '@/composables/useFormValidation'
import {
  calculateTicketPrice,
  findDuplicateDocumentSeats,
  validateHolderPhoneRequired,
} from '@/lib/reservas-validators'
import type {
  FareSource,
  PassengerDocumentType,
  ReservationCreatePayload,
  TripFareOption,
} from '@/services/reservas.service'
import { useAuthStore } from '@/stores/auth.store'
import { useNotificacionesStore } from '@/stores/notificaciones.store'
import { useReservasStore } from '@/stores/reservas.store'

export interface PassengerFormEntry {
  seat_number: number
  is_holder: boolean
  first_name: string
  last_name: string
  document_type: PassengerDocumentType
  document_number: string
  fare_key: string
}

export interface PassengerFormErrors {
  first_name?: string
  last_name?: string
  document_number?: string
  holder_email?: string
  holder_phone?: string
}

export function buildFareKey(source: FareSource, fareId: number | null): string {
  return `${source}:${fareId ?? 'default'}`
}

export function useReservationBooking() {
  const reservasStore = useReservasStore()
  const authStore = useAuthStore()
  const notificacionesStore = useNotificacionesStore()

  const {
    selectedTripForSeats,
    selectedSeatNumbers,
    tripFares,
    isLoadingTripFares,
    tripFaresError,
    isSubmittingReservation,
    reservationSubmitError,
    conflictingSeatNumbers,
    lastCreatedReservation,
  } = storeToRefs(reservasStore)

  const holderEmail = ref('')
  const holderPhone = ref('')
  const passengerForms = ref<PassengerFormEntry[]>([])
  const formErrors = ref<Record<number, PassengerFormErrors>>({})
  const globalFormError = ref<string | null>(null)
  const useProfileAutofill = ref(true)

  const fareOptionsMap = computed(() => {
    const map = new Map<string, TripFareOption>()
    for (const opt of tripFares.value?.options ?? []) {
      map.set(buildFareKey(opt.fare_source, opt.fare_id), opt)
    }
    return map
  })

  function getSelectedFareOption(entry: PassengerFormEntry): TripFareOption | null {
    return fareOptionsMap.value.get(entry.fare_key) ?? tripFares.value?.options[0] ?? null
  }

  function getPassengerTicketPrice(entry: PassengerFormEntry): number | null {
    const option = getSelectedFareOption(entry)
    if (option?.final_price !== null && option?.final_price !== undefined) {
      const parsed = Number(option.final_price)
      if (Number.isFinite(parsed)) return parsed
    }
    const effective =
      tripFares.value?.effective_price ?? selectedTripForSeats.value?.effective_price
    return calculateTicketPrice(effective, option?.discount_percentage ?? 0)
  }

  const totalAmount = computed(() => {
    let sum = 0
    for (const entry of passengerForms.value) {
      const price = getPassengerTicketPrice(entry)
      if (price !== null) {
        sum += price
      }
    }
    return Math.round(sum * 100) / 100
  })

  const anyPassengerRequiresVerification = computed(() =>
    passengerForms.value.some((entry) => getSelectedFareOption(entry)?.requires_verification),
  )

  const completedFormsCount = computed(() => {
    return passengerForms.value.filter((entry) => {
      const baseOk =
        entry.first_name.trim().length > 0 &&
        entry.last_name.trim().length > 0 &&
        entry.document_number.trim().length > 0
      if (!entry.is_holder) return baseOk
      return baseOk && holderEmail.value.trim().length > 0 && holderPhone.value.trim().length > 0
    }).length
  })

  function applyProfileToHolder() {
    const source = authStore.user
    const holder = passengerForms.value.find((p) => p.is_holder)
    if (!holder || !source) return

    holder.first_name = source.first_name || ''
    holder.last_name = source.last_name || ''
    holder.document_type =
      source.document_type === 'PASAPORTE' ? 'PASAPORTE' : 'CEDULA'
    holder.document_number = source.document_number || ''
    holderEmail.value = source.email || ''
    holderPhone.value = source.phone || ''
  }

  function clearHolderFields() {
    const holder = passengerForms.value.find((p) => p.is_holder)
    if (!holder) return
    holder.first_name = ''
    holder.last_name = ''
    holder.document_type = 'CEDULA'
    holder.document_number = ''
    holderEmail.value = ''
    holderPhone.value = ''
  }

  function ensureProfileLoadedAndAutofill() {
    if (useProfileAutofill.value) {
      applyProfileToHolder()
    }
  }

  watch(
    selectedSeatNumbers,
    (seats) => {
      const existingBySeat = new Map(passengerForms.value.map((p) => [p.seat_number, p]))
      const regularKey = buildFareKey('REGULAR', null)
      passengerForms.value = seats.map((seatNum, idx) => {
        const prev = existingBySeat.get(seatNum)
        if (prev) {
          return { ...prev, is_holder: idx === 0 }
        }
        return {
          seat_number: seatNum,
          is_holder: idx === 0,
          first_name: '',
          last_name: '',
          document_type: 'CEDULA',
          document_number: '',
          fare_key: regularKey,
        }
      })
      formErrors.value = {}
      globalFormError.value = null
      if (seats.length > 0 && useProfileAutofill.value) {
        void ensureProfileLoadedAndAutofill()
      }
    },
    { immediate: true },
  )

  watch(useProfileAutofill, (enabled) => {
    if (enabled) {
      void ensureProfileLoadedAndAutofill()
    } else {
      clearHolderFields()
    }
  })

  function validateAll(): boolean {
    const errors: Record<number, PassengerFormErrors> = {}
    globalFormError.value = null
    let isValid = true

    for (const entry of passengerForms.value) {
      const entryErr: PassengerFormErrors = {}
      const fnCheck = validateName(entry.first_name)
      if (!fnCheck.isValid) entryErr.first_name = fnCheck.errorMessage

      const lnCheck = validateName(entry.last_name)
      if (!lnCheck.isValid) entryErr.last_name = lnCheck.errorMessage

      const docCheck = validateDocument(entry.document_type, entry.document_number)
      if (!docCheck.isValid) entryErr.document_number = docCheck.errorMessage

      if (entry.is_holder) {
        const emailCheck = validateEmail(holderEmail.value)
        if (!emailCheck.isValid) entryErr.holder_email = emailCheck.errorMessage

        const phoneErr = validateHolderPhoneRequired(holderPhone.value)
        if (phoneErr) entryErr.holder_phone = phoneErr
      }

      if (Object.keys(entryErr).length > 0) {
        errors[entry.seat_number] = entryErr
        isValid = false
      }
    }

    const dupSeats = findDuplicateDocumentSeats(passengerForms.value)
    if (dupSeats.length > 0) {
      isValid = false
      globalFormError.value =
        'No se puede registrar el mismo documento de identidad en más de un ocupante dentro de la misma reserva.'
      for (const seatNum of dupSeats) {
        errors[seatNum] = {
          ...errors[seatNum],
          document_number: 'Documento duplicado en esta reserva',
        }
      }
    }

    formErrors.value = errors
    return isValid
  }

  async function submit() {
    if (!selectedTripForSeats.value) return null
    if (!validateAll()) return null

    const payload: ReservationCreatePayload = {
      trip_id: selectedTripForSeats.value.id,
      holder_email: holderEmail.value.trim(),
      holder_phone: holderPhone.value.trim(),
      passengers: passengerForms.value.map((entry) => {
        const option = getSelectedFareOption(entry)
        return {
          seat_number: entry.seat_number,
          is_holder: entry.is_holder,
          first_name: entry.first_name.trim(),
          last_name: entry.last_name.trim(),
          document_type: entry.document_type,
          document_number:
            entry.document_type === 'PASAPORTE'
              ? entry.document_number.trim().toUpperCase()
              : entry.document_number.trim(),
          fare_source: option?.fare_source ?? 'REGULAR',
          fare_id: option?.fare_id ?? null,
        }
      }),
    }

    const created = await reservasStore.submitReservation(payload)
    if (created) {
      // Refresh in-app notification bell count silently
      void notificacionesStore.fetchInitialNotifications()
    }
    return created
  }

  return {
    selectedTripForSeats,
    selectedSeatNumbers,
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
    applyProfileToHolder,
    validateAll,
    submit,
    backToSeatMap: reservasStore.backToSeatMap,
    goToHistoryTab: reservasStore.goToHistoryTab,
  }
}
