import type { ComponentProps } from 'react';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

import Sidebar from '../../src/layouts/components/Sidebar/Sidebar';

function renderSidebar(overrides: Partial<ComponentProps<typeof Sidebar>> = {}) {
  const onClose = vi.fn();
  const onToggleCollapse = vi.fn();

  const props: ComponentProps<typeof Sidebar> = {
    role: null,
    userName: 'Admin Test',
    userTitle: 'Administrator',
    isOpen: true,
    isCollapsed: false,
    onClose,
    onToggleCollapse,
    ...overrides,
  };

  render(
    <MemoryRouter>
      <Sidebar {...props} />
    </MemoryRouter>,
  );

  return { onClose, onToggleCollapse };
}

describe('Sidebar', () => {
  it('exposes an accessible close button when open', () => {
    renderSidebar();

    const button = screen.getByRole('button', {
      name: 'Close sidebar',
    });

    expect(button).toBeEnabled();
    expect(button).toHaveAttribute('type', 'button');
    expect(button).toHaveClass('sidebar-overlay--visible');
  });

  it('closes the sidebar when the overlay is clicked', async () => {
    const user = userEvent.setup();
    const { onClose } = renderSidebar();

    await user.click(screen.getByRole('button', { name: 'Close sidebar' }));

    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it.each(['{Enter}', ' '])('supports keyboard activation with %s', async (key) => {
    const user = userEvent.setup();
    const { onClose } = renderSidebar();

    const button = screen.getByRole('button', {
      name: 'Close sidebar',
    });

    await user.tab();

    expect(button).toHaveFocus();

    await user.keyboard(key);

    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('disables the overlay when the sidebar is closed', async () => {
    const user = userEvent.setup();
    const { onClose } = renderSidebar({ isOpen: false });

    const button = screen.getByRole('button', {
      name: 'Close sidebar',
    });

    expect(button).toBeDisabled();
    expect(button).not.toHaveClass('sidebar-overlay--visible');

    await user.click(button);

    expect(onClose).not.toHaveBeenCalled();
  });

  it('skips the disabled overlay during keyboard navigation', async () => {
    const user = userEvent.setup();

    renderSidebar({ isOpen: false });

    await user.tab();

    expect(screen.getByRole('button', { name: 'Close sidebar' })).not.toHaveFocus();

    expect(screen.getByRole('button', { name: 'Collapse sidebar' })).toHaveFocus();
  });

  it('calls onToggleCollapse when the collapse button is clicked', async () => {
    const user = userEvent.setup();
    const { onToggleCollapse } = renderSidebar();

    await user.click(screen.getByRole('button', { name: 'Collapse sidebar' }));

    expect(onToggleCollapse).toHaveBeenCalledTimes(1);
  });

  it('exposes the expand button when collapsed', async () => {
    const user = userEvent.setup();

    const { onToggleCollapse } = renderSidebar({
      isCollapsed: true,
    });

    await user.click(screen.getByRole('button', { name: 'Expand sidebar' }));

    expect(onToggleCollapse).toHaveBeenCalledTimes(1);
  });
});
