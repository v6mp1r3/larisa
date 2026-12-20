export interface ProductItem {
  id: string;
  tag: string;
  title: string;
  big: string;
  unit: string;
  text: string;
  ask: string;
  action?: { label: string; tab: 'card_open' | 'credit_open' | 'deposit_open' | 'payment' | 'bill' | 'exchange' };
  secondary?: { label: string; tab: 'bill' | 'exchange' };
}

export const PRODUCTS: ProductItem[] = [
  {
    id: 'credite',
    tag: 'Credite',
    title: 'Credit Simplu',
    big: '9,8%',
    unit: 'dobândă fixă',
    text: 'Aprobare rapidă online, fără drumuri la sucursală.',
    ask: 'Îmi trebuie un credit fără spravcă de salariu',
    action: { label: 'Cere credit', tab: 'credit_open' },
  },
  {
    id: 'carduri',
    tag: 'Carduri',
    title: 'Card Nistru',
    big: '0 MDL',
    unit: 'administrare',
    text: 'Administrare gratuită și cashback local instant.',
    ask: 'Cum fac rost de un card Nistru?',
    action: { label: 'Deschide card', tab: 'card_open' },
  },
  {
    id: 'depozite',
    tag: 'Depozite',
    title: 'Depozit Tezaur',
    big: '7,25%',
    unit: 'dobândă anuală',
    text: 'Economii sigure, cu dobânda plătită lunar.',
    ask: 'Ce dobândă am la Depozit Tezaur?',
    action: { label: 'Deschide depozit', tab: 'deposit_open' },
  },
  {
    id: 'plati',
    tag: 'Plăți',
    title: 'Plăți și transferuri',
    big: '0 MDL',
    unit: 'între conturi Nistru Banca',
    text: 'Facturi, transferuri și plăți recurente într-un singur loc.',
    ask: 'Cât costă un transfer între conturi?',
    action: { label: 'Trimite bani', tab: 'payment' },
    secondary: { label: 'Plătește facturi', tab: 'bill' },
  },
];
