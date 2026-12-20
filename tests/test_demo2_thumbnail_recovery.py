"""Recover a matching comparator plot/thumbnail directly from durable transaction evidence."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tests.test_promote_demo2_validated_release import (
    ROOT, TARGET, build_active_site, figure, promoter, set_active_payload,
)


class ComparatorThumbnailRecoveryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        build_active_site(self.root)
        self.active = self.root / promoter.ACTIVE_ROOT_RELATIVE
        self.transactions = self.root / promoter.TRANSACTION_ROOT_RELATIVE
        self.old = figure('[{"x":[1]}]')
        self.new = figure('[{"x":[1,2]}]')
        set_active_payload(self.root, TARGET, self.old)
        self.image = self.root / promoter.RESTART_THUMBNAIL
        self.image.parent.mkdir(parents=True)
        self.old_image = (ROOT / promoter.RESTART_THUMBNAIL).read_bytes()
        self.new_image = (ROOT / promoter.RESTART_THUMBNAIL.with_name("retaining-wall-source-values.webp")).read_bytes()
        self.image.write_bytes(self.old_image)

    def publish(self, changed_figure=True):
        with promoter._lock(self.transactions):
            return promoter._promote_outputs_locked(self.root, self.active, self.transactions,
                {TARGET: self.new if changed_figure else self.old}, ["weekly"], self.new_image)

    def verify_pair(self, plot, image):
        self.assertEqual((self.active / TARGET).read_bytes(), plot)
        self.assertEqual(self.image.read_bytes(), image)

    def check_crash(self, step, *, changed_figure=True):
        set_phase = promoter._set_phase
        exchange = promoter._rename_exchange
        def phase(path, journal, value):
            if step == "after-image" and value == promoter.PHASE_COMMITTED:
                raise KeyboardInterrupt
            set_phase(path, journal, value)
            if step == "committed" and value == promoter.PHASE_COMMITTED:
                raise KeyboardInterrupt
        def exchange_tree(left, right):
            if step == "before-exchange":
                raise KeyboardInterrupt
            exchange(left, right)
        def after_tree():
            if step == "after-tree":
                raise KeyboardInterrupt
        with (patch.object(promoter,"_rename_exchange",side_effect=exchange_tree),
              patch.object(promoter,"_after_exchange",side_effect=after_tree),
              patch.object(promoter,"_set_phase",side_effect=phase),
              self.assertRaises(KeyboardInterrupt)):
            self.publish(changed_figure)
        transaction = next(p for p in self.transactions.iterdir() if p.is_dir())
        journal = promoter._journal(transaction)
        self.assertEqual(journal["version"],3)
        for label, image in (("old",self.old_image),("new",self.new_image)):
            self.assertEqual((transaction / (label+"-thumbnail.webp")).read_bytes(),image)
            self.assertEqual(journal["thumbnail_sha256"][label],hashlib.sha256(image).hexdigest())
        latest = self.new if changed_figure else self.old
        self.verify_pair(self.old if step=="before-exchange" else latest,
                         self.old_image if step in ("before-exchange","after-tree") else self.new_image)
        return transaction

    def recover(self, transaction, status):
        result = promoter.recover_transaction(transaction.name, site_root=self.root)
        self.assertEqual(result["status"],status)

    def test_before_exchange_restores_previous_pair_and_allows_clean_retry(self):
        transaction=self.check_crash("before-exchange")
        self.recover(transaction,"ROLLED_BACK")
        self.verify_pair(self.old,self.old_image)
        self.assertEqual(self.publish()["status"],"PROMOTED")
        self.verify_pair(self.new,self.new_image)

    def test_after_tree_before_image_requires_no_staged_inputs(self):
        transaction=self.check_crash("after-tree")
        self.recover(transaction,"ROLLED_BACK")
        self.verify_pair(self.old,self.old_image)
        self.recover(transaction,"ROLLED_BACK")

    def test_after_both_writes_before_commit_rolls_back_both(self):
        transaction=self.check_crash("after-image")
        self.recover(transaction,"ROLLED_BACK")
        self.verify_pair(self.old,self.old_image)

    def test_interruption_during_recovery_can_be_recovered_again(self):
        transaction=self.check_crash("after-image")
        with patch.object(promoter,"_publish_restart_thumbnail",side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.recover(transaction,"ROLLED_BACK")
        self.verify_pair(self.old,self.new_image)
        self.recover(transaction,"ROLLED_BACK")
        self.verify_pair(self.old,self.old_image)

    def test_a_new_publication_recovers_the_pending_pair_before_accepting_data(self):
        transaction=self.check_crash("after-tree")
        result=promoter.promote_prepared_outputs({TARGET:self.old},["following"],site_root=self.root)
        self.assertEqual(result["status"],"ALREADY_ACTIVE")
        self.assertEqual(promoter._journal(transaction)["phase"],promoter.PHASE_ROLLED_BACK)
        self.verify_pair(self.old,self.old_image)

    def test_committed_retains_new_pair_and_repairs_identified_old_image(self):
        transaction=self.check_crash("committed")
        self.recover(transaction,"COMMITTED")
        self.image.write_bytes(self.old_image)
        self.recover(transaction,"COMMITTED")
        self.verify_pair(self.new,self.new_image)

    def test_corrupt_backup_or_unrecognized_active_image_fails_before_exchanging_tree(self):
        transaction=self.check_crash("after-tree")
        image=transaction/"new-thumbnail.webp"
        image.write_bytes(b"corrupt")
        with self.assertRaisesRegex(promoter.Demo2PromotionError,"RECOVERY_DIVERGED"):
            self.recover(transaction,"ROLLED_BACK")
        self.verify_pair(self.new,self.old_image)
        image.write_bytes(self.new_image)
        self.image.write_bytes(b"unknown")
        with self.assertRaisesRegex(promoter.Demo2PromotionError,"RECOVERY_DIVERGED"):
            self.recover(transaction,"ROLLED_BACK")
        self.verify_pair(self.new,b"unknown")

    def test_thumbnail_only_crash_is_recoverable_when_trees_have_identical_hashes(self):
        transaction=self.check_crash("after-image",changed_figure=False)
        self.recover(transaction,"ROLLED_BACK")
        self.verify_pair(self.old,self.old_image)
