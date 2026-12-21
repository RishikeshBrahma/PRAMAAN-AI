import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Button, ConfirmDialog, Modal } from './controls'
import { DataTable } from './data'
import { Progress } from './feedback'

afterEach(cleanup)
it('traps and restores dialog focus with Escape', async () => {
  const user = userEvent.setup()
  render(
    <Modal trigger={<Button>Open</Button>} title="Source" description="Source details">
      <p>Details</p>
    </Modal>,
  )
  const trigger = screen.getByRole('button', { name: 'Open' })
  await user.click(trigger)
  expect(screen.getByRole('dialog', { name: 'Source' })).toBeVisible()
  await user.keyboard('{Escape}')
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  expect(trigger).toHaveFocus()
})
it('confirms only on explicit action', async () => {
  const callback = vi.fn()
  const user = userEvent.setup()
  render(
    <ConfirmDialog
      trigger={<Button>Open</Button>}
      title="Confirm change"
      description="Continue?"
      onConfirm={callback}
    />,
  )
  await user.click(screen.getByRole('button', { name: 'Open' }))
  await user.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(callback).not.toHaveBeenCalled()
  await user.click(screen.getByRole('button', { name: 'Open' }))
  await user.click(screen.getByRole('button', { name: 'Confirm' }))
  expect(callback).toHaveBeenCalledOnce()
})
it('exposes table headings and bounded progress', () => {
  render(
    <>
      <DataTable
        caption="Orders"
        rows={[{ id: '1' }]}
        rowKey={(r) => r.id}
        columns={[{ heading: 'Order', cell: (r) => r.id }]}
      />
      <Progress value={8} total={5} />
    </>,
  )
  expect(screen.getByRole('columnheader', { name: 'Order' })).toBeVisible()
  expect(screen.getByRole('progressbar')).toHaveAttribute('value', '5')
})
