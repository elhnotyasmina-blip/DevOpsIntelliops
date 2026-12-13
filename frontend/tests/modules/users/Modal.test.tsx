import { fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { Modal } from '../../../src/modules/users/components/Modal';

function renderModal() {
  const onClose = vi.fn();

  const result = render(
    <Modal title="Test dialog" onClose={onClose} footer={<button onClick={onClose}>Cancel</button>}>
      <p>Dialog content</p>
    </Modal>,
  );

  return { onClose, ...result };
}

describe('Modal', () => {
  it('renders the title, content and footer', () => {
    renderModal();

    expect(screen.getByText('Test dialog')).toBeInTheDocument();
    expect(screen.getByText('Dialog content')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Cancel' })).toBeInTheDocument();
  });

  it('exposes an accessible dialog with a name', () => {
    renderModal();

    const dialog = screen.getByRole('dialog', {
      name: 'Test dialog',
    });

    expect(dialog).toBeInTheDocument();
    expect(dialog).toHaveAttribute('aria-modal', 'true');
  });

  it('closes when the backdrop is pressed', () => {
    const { onClose } = renderModal();

    fireEvent.mouseDown(screen.getByRole('button', { name: 'Close dialog' }));

    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('does not close when clicking inside the dialog', async () => {
    const user = userEvent.setup();
    const { onClose } = renderModal();

    await user.click(screen.getByText('Dialog content'));

    expect(onClose).not.toHaveBeenCalled();
  });

  it('closes when Escape is pressed', async () => {
    const user = userEvent.setup();
    const { onClose } = renderModal();

    await user.keyboard('{Escape}');

    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('does not close when another key is pressed', async () => {
    const user = userEvent.setup();
    const { onClose } = renderModal();

    await user.keyboard('{Enter}');

    expect(onClose).not.toHaveBeenCalled();
  });

  it('closes through the cancel button', async () => {
    const user = userEvent.setup();
    const { onClose } = renderModal();

    await user.click(screen.getByRole('button', { name: 'Cancel' }));

    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('removes the keyboard listener when unmounted', () => {
    const { onClose, unmount } = renderModal();

    unmount();

    fireEvent.keyDown(document, { key: 'Escape' });

    expect(onClose).not.toHaveBeenCalled();
  });
});
