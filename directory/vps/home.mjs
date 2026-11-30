// Editorial campaigns use stable public IDs, never a creator's PC address.
export function homeCampaigns(now=Date.now()) {
  const campaign={id:'christmas-2026',creator_id:'bcaad03d-a4dc-426b-94c7-ac6b98827503',
    channel_id:'d674d511b58cf176',label:'Christmas spotlight',
    ends_at:'2026-12-26T04:00:00Z'};
  campaign.ends_at_epoch_ms=Date.parse(campaign.ends_at);
  return now<Date.parse(campaign.ends_at)?[campaign]:[];
}
