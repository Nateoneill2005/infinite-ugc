-- Social refund: require attestation that post promotes Infinite UGC

ALTER TABLE social_refund_submissions ADD COLUMN promotes_infinite_ugc INTEGER NOT NULL DEFAULT 0;
ALTER TABLE social_refund_submissions ADD COLUMN promotion_notes TEXT;
