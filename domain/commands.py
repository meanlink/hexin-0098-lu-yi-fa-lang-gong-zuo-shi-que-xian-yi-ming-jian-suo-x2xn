"""Command dispatch for the enamel atlas workshop."""
from domain import editions, evidence, lexemes, reconciliation, search, specimens, taxonomy

EVERYONE = ("viewer","operator","admin")
CURATORS = ("operator","admin")
AUTHORITY = ("admin",)

OPERATIONS = {
    "record-defect":(taxonomy.record,AUTHORITY),
    "retire-defect":(taxonomy.retire,AUTHORITY),
    "inspect-defect":(taxonomy.lookup,EVERYONE),
    "browse-defects":(taxonomy.browse,EVERYONE),
    "compare-observations":(taxonomy.compare_observations,EVERYONE),
    "register-specimen":(specimens.record_plate,CURATORS),
    "hide-specimen":(specimens.hide_plate,AUTHORITY),
    "inspect-specimen":(specimens.inspect_plate,CURATORS),
    "write-caption":(specimens.write_caption,CURATORS),
    "approve-caption":(specimens.approve_caption,AUTHORITY),
    "propose-alignment":(lexemes.propose,CURATORS),
    "inspect-hypotheses":(lexemes.rivals,CURATORS),
    "alignment-lineage":(lexemes.review_lineage,CURATORS),
    "withdraw-alignment":(lexemes.withdraw,AUTHORITY),
    "register-source":(evidence.register_source,CURATORS),
    "retract-source":(evidence.retract_source,AUTHORITY),
    "cite-alignment":(evidence.add_attestation,CURATORS),
    "check-alignment":(evidence.inspect,CURATORS),
    "decide-alignment":(evidence.decide,AUTHORITY),
    "review-lexicon":(editions.review_release,CURATORS),
    "publish-lexicon":(editions.publish,AUTHORITY),
    "lexicon-history":(editions.release_history,EVERYONE),
    "lexicon-review-queue":(editions.review_flags,CURATORS),
    "reconciliation-ledger":(reconciliation.review_ledger,CURATORS),
    "cross-language-search":(search.cross_lookup,EVERYONE),
    "cross-language-batch":(search.batch_lookup,EVERYONE),
}

NO_REPLAY = frozenset({
    "inspect-defect","browse-defects","compare-observations","inspect-specimen","inspect-hypotheses",
    "check-alignment","alignment-lineage","review-lexicon","lexicon-history","cross-language-search",
    "cross-language-batch","lexicon-review-queue","reconciliation-ledger",
})

worker_once = editions.monitor_release
