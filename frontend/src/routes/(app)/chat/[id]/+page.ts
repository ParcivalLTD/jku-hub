import type { PageLoad } from './$types';

export const load: PageLoad = ({ params }) => ({ fullHeight: true, id: Number(params.id) });
