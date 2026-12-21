from types import SimpleNamespace
from unittest.mock import DEFAULT, patch

from django.test import SimpleTestCase, TestCase
from model_bakery import baker

from audit.models import SingleAuditChecklist
from audit.models.constants import STATUS
from users.models import StaffUser

from curation.management.commands import update_after_submission as command


class UpdateAfterSubmissionCommandTests(SimpleTestCase):
    base = {"report_id": "report-1", "email": "staff@example.gov"}

    def test_empty_values_and_pair_validation(self):
        for value in (None, "", {}, []):
            with self.subTest(value=value):
                self.assertTrue(command.nonelike(value))
        self.assertFalse(command.nonelike(False))
        self.assertFalse(command.nonelike("value"))
        self.assertFalse(command.validate_combos({}))
        self.assertFalse(command.validate_combos({"old_ein": "123456789"}))
        self.assertFalse(
            command.validate_combos(
                {
                    "old_ein": "123456789",
                    "new_ein": "987654321",
                    "old_auditee_name": "Old",
                    "new_auditee_name": "New",
                }
            )
        )

    @patch.object(command, "get_sac_with_uei")
    def test_uei_validation(self, lookup):
        opts = dict(self.base, old_uei="GNU9RNVE6J68", new_uei="ABCDEF123456")
        self.assertTrue(command.validate_combos(opts))
        lookup.assert_called_once_with(opts)
        self.assertFalse(command.validate_combos(dict(opts, new_uei="bad")))
        lookup.side_effect = command.SingleAuditChecklist.DoesNotExist
        self.assertFalse(command.validate_combos(opts))

    @patch.object(command, "get_sac_with_ein_to_update")
    def test_ein_validation(self, lookup):
        opts = dict(self.base, old_ein="123456789", new_ein="987654321")
        self.assertTrue(command.validate_combos(opts))
        lookup.assert_called_once_with(opts)
        for field in ("old_ein", "new_ein"):
            with self.subTest(field=field):
                self.assertFalse(command.validate_combos(dict(opts, **{field: "bad"})))
        lookup.side_effect = command.SingleAuditChecklist.DoesNotExist
        self.assertFalse(command.validate_combos(opts))

    @patch.object(command, "get_sac_with_auditee_name_to_update")
    def test_name_validation(self, lookup):
        opts = dict(self.base, old_auditee_name="Old", new_auditee_name="New")
        self.assertTrue(command.validate_combos(opts))
        lookup.assert_called_once_with(opts)
        self.assertEqual(
            command.validate_auditee_name_options(dict(opts, old_auditee_name="")),
            (False, True),
        )
        self.assertEqual(
            command.validate_auditee_name_options(dict(opts, new_auditee_name="")),
            (True, False),
        )
        lookup.side_effect = command.SingleAuditChecklist.DoesNotExist
        self.assertFalse(command.validate_combos(opts))

    @patch.object(command, "get_sac_with_report_id")
    def test_tribal_authorization_validation(self, lookup):
        lookup.return_value = SimpleNamespace(
            general_information={"user_provided_organization_type": "tribal"},
            tribal_data_consent={"is_tribal_information_authorized_to_be_public": True},
        )
        opts = dict(self.base, old_authorization="YES", new_authorization="NO")
        self.assertTrue(command.validate_combos(opts))
        self.assertFalse(command.validate_combos(dict(opts, new_authorization="YES")))
        self.assertFalse(
            command.validate_combos(
                dict(opts, old_authorization="NO", new_authorization="YES")
            )
        )
        lookup.return_value.general_information["user_provided_organization_type"] = (
            "state"
        )
        self.assertFalse(command.validate_combos(opts))

    @patch.object(command, "get_sac_with_report_id")
    def test_entity_type_validation(self, lookup):
        lookup.return_value = SimpleNamespace(
            general_information={"user_provided_organization_type": "state"}
        )
        opts = dict(
            self.base,
            old_entity_type="state",
            new_entity_type="tribal",
            certifying_auditee_email="auditee@example.gov",
            make_private="true",
        )
        self.assertTrue(command.validate_combos(opts))
        self.assertFalse(
            command.validate_combos(dict(opts, certifying_auditee_email=None))
        )
        self.assertFalse(command.validate_combos(dict(opts, make_private=None)))
        self.assertFalse(command.validate_combos(dict(opts, old_entity_type="local")))
        self.assertFalse(command.validate_combos(dict(opts, new_entity_type="state")))
        lookup.return_value.general_information["user_provided_organization_type"] = (
            "tribal"
        )
        from_tribal = dict(opts, old_entity_type="tribal", new_entity_type="state")
        self.assertTrue(command.validate_combos(from_tribal))
        self.assertFalse(command.validate_combos(dict(from_tribal, make_private=None)))
        lookup.side_effect = command.SingleAuditChecklist.DoesNotExist
        self.assertFalse(command.validate_combos(opts))

    def test_command_dispatches_only_selected_update(self):
        parser = command.Command().create_parser("manage.py", "update_after_submission")
        cases = (
            ("uei", "GNU9RNVE6J68", "ABCDEF123456", "update_uei", ()),
            ("authorization", "YES", "NO", "update_authorized_public", ()),
            ("ein", "123456789", "987654321", "update_simple_gen_field", ("ein",)),
            (
                "auditee_name",
                "Old",
                "New",
                "update_simple_gen_field",
                ("auditee_name",),
            ),
            ("entity_type", "state", "tribal", "update_entity_type", ()),
        )
        for field, old, new, handler, extra in cases:
            with self.subTest(field=field):
                options = vars(
                    parser.parse_args(
                        [
                            "--report_id",
                            self.base["report_id"],
                            "--email",
                            self.base["email"],
                            f"--old_{field}",
                            old,
                            f"--new_{field}",
                            new,
                        ]
                    )
                )
                with patch.object(command, "validate_inputs", return_value=True):
                    with patch.multiple(
                        command,
                        update_uei=DEFAULT,
                        update_authorized_public=DEFAULT,
                        update_simple_gen_field=DEFAULT,
                        update_entity_type=DEFAULT,
                    ) as updates:
                        command.Command().handle(**options)
                        updates[handler].assert_called_once_with(options, *extra)
                        for key, mock in updates.items():
                            if key != handler:
                                mock.assert_not_called()

    @patch.object(command, "validate_inputs", return_value=False)
    def test_invalid_command_exits_before_update(self, validate):
        with patch.object(command, "update_uei") as update:
            with self.assertRaises(SystemExit) as error:
                command.Command().handle(**self.base)
            self.assertEqual(error.exception.code, -1)
            update.assert_not_called()


class UpdateAfterSubmissionInputTests(TestCase):
    def test_inputs_require_existing_disseminated_report_and_staff(self):
        report = baker.make(
            SingleAuditChecklist,
            report_id="2024-06-GSAFAC-0000000001",
            submission_status=STATUS.DISSEMINATED,
            general_information={"ein": "123456789"},
        )
        in_progress = baker.make(
            SingleAuditChecklist,
            report_id="2024-06-GSAFAC-0000000002",
            submission_status=STATUS.IN_PROGRESS,
            general_information={"ein": "123456789"},
        )
        staff = baker.make(StaffUser, staff_email="staff@example.gov")
        options = {
            "report_id": report.report_id,
            "email": staff.staff_email,
            "old_ein": "123456789",
            "new_ein": "987654321",
        }
        self.assertTrue(command.validate_inputs(options))

        cases = {
            "invalid new EIN": {"new_ein": "bad"},
            "old EIN does not match": {"old_ein": "111111111"},
            "missing staff": {"email": "missing@example.gov"},
            "report not disseminated": {"report_id": in_progress.report_id},
            "missing report": {"report_id": "missing-report"},
        }
        for case, overrides in cases.items():
            with self.subTest(case=case):
                self.assertFalse(command.validate_inputs(dict(options, **overrides)))
