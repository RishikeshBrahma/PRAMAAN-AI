import { Tabs } from 'radix-ui'
import type { ReactNode } from 'react'
export function TabGroup({
  items,
  defaultValue,
  onValueChange,
}: {
  items: { value: string; label: string; content: ReactNode }[]
  defaultValue: string
  onValueChange?: (value: string) => void
}) {
  return (
    <Tabs.Root defaultValue={defaultValue} onValueChange={onValueChange}>
      <Tabs.List className="tabs-list" aria-label="View filter">
        {items.map((item) => (
          <Tabs.Trigger className="tab" key={item.value} value={item.value}>
            {item.label}
          </Tabs.Trigger>
        ))}
      </Tabs.List>
      {items.map((item) => (
        <Tabs.Content key={item.value} value={item.value} className="tab-content">
          {item.content}
        </Tabs.Content>
      ))}
    </Tabs.Root>
  )
}
