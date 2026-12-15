import { mount } from '@vue/test-utils'
import { defineComponent } from 'vue'
import { describe, expect, it } from 'vitest'
import PagedRows from '@/components/PagedRows.vue'

const Table = defineComponent({
  components: { PagedRows },
  props: { items: { type: Array, required: true } },
  template: '<PagedRows :items="items" v-slot="{ rows }"><div v-for="row in rows" :key="row" class="row">{{ row }}</div></PagedRows>',
})

describe('Paginación de tablas', () => {
  it('cambia de página y tamaño, incluye la última fila y reinicia al filtrar', async () => {
    const items = Array.from({ length: 51 }, (_, i) => i + 1)
    const view = mount(Table, { props: { items } })
    const next = view.get('button[aria-label="Siguiente"]')
    const back = view.get('button[aria-label="Anterior"]')
    expect(back.attributes('disabled')).toBeDefined()
    expect(view.findAll('.row')).toHaveLength(10)
    await next.trigger('click')
    expect(view.text()).toContain('Mostrando 11–20 de 51')
    await back.trigger('click')
    for (const size of [25, 50]) {
      await view.get('select').setValue(String(size))
      expect(view.findAll('.row')).toHaveLength(size)
      expect(view.get('.row').text()).toBe('1')
      await next.trigger('click')
    }
    expect(view.get('.row').text()).toBe('51')
    expect(next.attributes('disabled')).toBeDefined()
    await view.setProps({ items: [47] })
    expect(view.text()).toContain('Mostrando 1–1 de 1')
    await view.setProps({ items: [] })
    expect(view.text()).toContain('Mostrando 0–0 de 0')
  })
})
