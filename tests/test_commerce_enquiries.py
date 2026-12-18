from worldcore.commerce_enquiries import CommerceEnquiryStore


def test_planned_offering_can_receive_non_binding_enquiry(tmp_path):
    store = CommerceEnquiryStore(tmp_path / "commerce.db")
    enquiry = store.create(
        customer_id="customer-1",
        offering_id="pico.intelligence",
        message="Please notify me when available.",
    )
    assert enquiry["customer_id"] == "customer-1"
    assert enquiry["offering_id"] == "pico.intelligence"
    assert enquiry["status"] == "open"
    assert store.get(enquiry["enquiry_id"], customer_id="customer-1")["enquiry_id"] == enquiry["enquiry_id"]


def test_enquiry_is_scoped_to_customer(tmp_path):
    store = CommerceEnquiryStore(tmp_path / "commerce.db")
    enquiry = store.create(customer_id="customer-1", offering_id="ai.orchestration")
    assert store.get(enquiry["enquiry_id"], customer_id="customer-2") is None
    assert store.list_for_customer("customer-2") == []


def test_free_core_and_unknown_offerings_are_rejected(tmp_path):
    store = CommerceEnquiryStore(tmp_path / "commerce.db")
    for offering_id, expected in (("worldcore.free", ValueError), ("not.real", KeyError)):
        try:
            store.create(customer_id="customer-1", offering_id=offering_id)
        except expected:
            pass
        else:
            raise AssertionError(f"{offering_id} must not create a sales enquiry")


def test_enquiry_message_and_customer_are_validated(tmp_path):
    store = CommerceEnquiryStore(tmp_path / "commerce.db")
    for customer_id, message in (("", ""), ("customer-1", "x" * 4001)):
        try:
            store.create(customer_id=customer_id, offering_id="pico.intelligence", message=message)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid enquiry data must be rejected")


def test_status_transition_rejects_unknown_values(tmp_path):
    store = CommerceEnquiryStore(tmp_path / "commerce.db")
    enquiry = store.create(customer_id="customer-1", offering_id="workspace.business")
    updated = store.update_status(enquiry["enquiry_id"], status="qualified", actor_id="admin-1")
    assert updated["status"] == "qualified"
    try:
        store.update_status(enquiry["enquiry_id"], status="paid", actor_id="admin-1")
    except ValueError:
        pass
    else:
        raise AssertionError("A sales enquiry must never become a paid order")



def test_admin_status_change_is_audited_and_list_is_filterable(tmp_path):
    store = CommerceEnquiryStore(tmp_path / "commerce.db")
    enquiry = store.create(customer_id="customer-1", offering_id="pico.intelligence")
    updated = store.update_status(
        enquiry["enquiry_id"], status="qualified", actor_id="global-admin-1"
    )
    assert updated["status"] == "qualified"
    assert store.list_all(status="qualified")[0]["enquiry_id"] == enquiry["enquiry_id"]
    events = store.audit_history(enquiry_id=enquiry["enquiry_id"])
    assert len(events) == 1
    assert events[0]["actor_id"] == "global-admin-1"
    assert events[0]["previous_status"] == "open"
    assert events[0]["new_status"] == "qualified"


def test_repeating_same_status_does_not_create_duplicate_audit_event(tmp_path):
    store = CommerceEnquiryStore(tmp_path / "commerce.db")
    enquiry = store.create(customer_id="customer-1", offering_id="pico.intelligence")
    store.update_status(enquiry["enquiry_id"], status="open", actor_id="global-admin-1")
    assert store.audit_history(enquiry_id=enquiry["enquiry_id"]) == []

def test_in_memory_database_persists_across_connections():
    store = CommerceEnquiryStore(":memory:")
    enquiry = store.create(customer_id="memory-customer", offering_id="pico.intelligence")
    assert store.get(enquiry["enquiry_id"], customer_id="memory-customer") is not None
    assert store.list_for_customer("memory-customer")[0]["enquiry_id"] == enquiry["enquiry_id"]
    updated = store.update_status(enquiry["enquiry_id"], status="qualified", actor_id="admin-1")
    assert updated["status"] == "qualified"
    assert len(store.audit_history(enquiry_id=enquiry["enquiry_id"])) == 1
