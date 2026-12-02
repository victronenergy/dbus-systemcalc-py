from delegates.base import SystemCalcDelegate

class AcInverters(SystemCalcDelegate):
	""" Keeps a per-device setting that decides whether an inverter or
	    inverter/charger is included in the system-wide AC totals. This
	    allows excluding inverters that would otherwise be counted twice,
	    eg when inverters are connected in series. """

	SERVICE_TYPES = ('vebus', 'multi', 'inverter')

	def __init__(self):
		super(AcInverters, self).__init__()
		self._items = {}

	def device_added(self, service, instance, *args, **kwargs):
		service_type = service.split('.')[2]
		if service_type in self.SERVICE_TYPES:
			self._items[service] = self._settings.addSetting(
				f"/Settings/SystemSetup/AcSystem/Inverters/{service_type}_{instance}/Include",
				1, 0, 1)

	def device_removed(self, service, instance):
		self._items.pop(service, None)

	def included(self, service):
		""" Returns True if this service should be counted in the AC
		    totals. Defaults to True. """
		try:
			return self._items[service].get_value() != 0
		except KeyError:
			return True
