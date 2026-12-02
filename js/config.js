// Project configuration — editable for credits, graphics defaults, and ambient volume.
export const CONFIG = {
  title: {
    overline: 'A CONVERSATION WITH',
    main: 'SIR ARTHUR CONAN DOYLE',
    subtitle: 'Crowborough, Sussex · 1927',
    locationCard: 'Windlesham, Crowborough — 1927',
  },
  credits: {
    students: 'An English pair project', // Update with student names
  },
  // Visual quality default ('high' | 'low')
  defaultQuality: 'high',
  // Subtle ambient audio volume (0..1) so live classroom voices always stay front and center
  ambientVolume: 0.10,
};
