import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import Rewards from './Rewards';
import { api } from '../api/client';

vi.mock('../api/client', () => ({
  api: {
    citizenCoins: vi.fn(),
  },
}));

describe('Citizen Rewards / Coins Page', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('displays coin balance, rupee conversion, rule card, history, and placeholder redeem modal without deducting', async () => {
    (api.citizenCoins as any).mockResolvedValue({
      total_points: 40,
      rupee_value: 8,
      min_redeem_points: 100,
      min_redeem_rupees: 20,
      points_per_report: 20,
      conversion_rate: '5 points = ₹1',
      can_redeem: false,
      transactions: [
        {
          id: 'tx_1',
          report_id: 'rpt_coin_001',
          incident_id: 'inc_coin_001',
          points: 20,
          department_name: 'Public Works',
          created_at: '2026-12-17T08:00:00Z',
        },
        {
          id: 'tx_2',
          report_id: 'rpt_coin_002',
          incident_id: 'inc_coin_002',
          points: 20,
          department_name: 'Sanitation & Waste Management',
          created_at: '2026-12-17T09:00:00Z',
        },
      ],
    });

    render(
      <MemoryRouter>
        <Rewards />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByTestId('coin-balance')).toHaveTextContent('40 pts');
    });
    expect(screen.getByTestId('rupee-value')).toHaveTextContent('₹8');
    expect(screen.getByText(/1 assigned report = 20 points/i)).toBeInTheDocument();
    expect(screen.getByText(/60 points remaining/i)).toBeInTheDocument();
    expect(screen.getByText('rpt_coin_001')).toBeInTheDocument();
    expect(screen.getByText('Public Works')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Redeem Coins/i }));
    expect(screen.getByText('This feature is yet to come.')).toBeInTheDocument();
    // Coins are never deducted
    expect(screen.getByTestId('coin-balance')).toHaveTextContent('40 pts');
  });
});
