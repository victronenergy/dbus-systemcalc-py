from functools import partial
from delegates.base import SystemCalcDelegate
from delegates.multi import Multi

INPUT_TYPE_TEXT = {0: 'Not used', 1: 'Grid', 2: 'Genset', 3: 'Shore'}

PHASES = ('L1', 'L2', 'L3')

class AcSource(object):
	def __init__(self, monitor, service, instance):
		self.monitor = monitor
		self.service = service
		self.instance = instance

	@property
	def product_id(self):
		return self.monitor.get_value(self.service, '/ProductId')

	@property
	def device_type(self):
		return self.monitor.get_value(self.service, '/DeviceType')

class GridMeter(AcSource):
	@property
	def device_type(self):
		# If grid meter has no DeviceType, use 0 as a generic marker.
		return self.monitor.get_value(self.service, '/DeviceType', 0)

class InverterCharger(AcSource):
	@property
	def active_input(self):
		return self.monitor.get_value(self.service, '/Ac/ActiveIn/ActiveInput')

	@property
	def number_of_inputs(self):
		return self.monitor.get_value(self.service, '/Ac/NumberOfAcInputs')

	@property
	def input_types(self):
		return [(i, self.monitor.get_value(self.service,
			'/Ac/In/{}/Type'.format(i+1))) for i in range(self.number_of_inputs or 0)]

	@property
	def gridparallel(self):
		# Multi-RS units can run grid-parallel
		return True

	@property
	def feedback_enabled(self):
		# Multi-RS always feeds excess PV into grid
		return True

class AcInputs(SystemCalcDelegate):
	def __init__(self):
		super(AcInputs, self).__init__()
		self.gridmeters = {}
		self.gensetmeters = {}
		self.inverterchargers = {}
		self.chargers = {}
		self.acloads = set() # Things that indicate the presence of loads
		self.gridmeter = None
		self.gensetmeter = None
		self.invertercharger = None

	def set_sources(self, dbusmonitor, settings, dbusservice):
		SystemCalcDelegate.set_sources(self, dbusmonitor, settings, dbusservice)

		# The configured type of each AC input, keeping the input number,
		# unlike the compacted /Ac/In/N/ list. Writable, so that the setup
		# can be adjusted here where /Ac/SystemSetup/In/Adjustable says so.
		for n in (1, 2):
			self._dbusservice.add_path(f'/Ac/SystemSetup/In/{n}/Type',
				value=None, writeable=True,
				gettextcallback=self._input_type_text,
				onchangecallback=partial(self._set_input_type, n))

	@staticmethod
	def _input_type_text(path, value):
		return INPUT_TYPE_TEXT.get(value, 'Unknown')

	@property
	def adjustable(self):
		""" The AC input setup can only be adjusted here if it lives in
		    the settings, which is the case for a VE.Bus Multi. A Multi-RS keeps
		    it on the device, and without an inverter/charger the types are
		    taken from the meters on the bus. """
		return Multi.instance.multi is not None

	def _set_input_type(self, n, path, value):
		if not self.adjustable:
			return False
		try:
			value = int(value)
		except (TypeError, ValueError):
			return False
		if value not in INPUT_TYPE_TEXT:
			return False
		self._dbusmonitor.set_value('com.victronenergy.settings',
			f'/Settings/SystemSetup/AcInput{n}', value)
		return True

	def get_input(self):
		return [('com.victronenergy.acsystem', [
					'/Ac/ActiveIn/ActiveInput',
					'/Ac/NumberOfAcInputs',
					'/Ac/In/1/Type',
					'/Ac/In/2/Type']),
				('com.victronenergy.grid', [
					'/ProductId',
					'/DeviceType', 
				]),
				('com.victronenergy.settings', [
					'/Settings/CGwacs/PreventFeedback',
					'/Settings/SystemSetup/AcInput1',
					'/Settings/SystemSetup/AcInput2'
				]),
				('com.victronenergy.heatpump', [
					'/ProductId']),
				('com.victronenergy.charger', [
					'/ProductId',
					'/Ac/In/L1/P',
					'/Ac/In/L2/P',
					'/Ac/In/L3/P',
					'/Ac/In/L1/I',
					'/Ac/In/L2/I',
					'/Ac/In/L3/I',
					'/Dc/0/Voltage',
					'/Dc/0/Current',
					'/Dc/1/Voltage',
					'/Dc/1/Current',
					'/Dc/2/Voltage',
					'/Dc/2/Current']),
		]

	def get_output(self):
		return [('/Ac/In/0/ServiceName', {'gettext': '%s'}),
				('/Ac/In/0/ServiceType', {'gettext': '%s'}),
				('/Ac/In/0/DeviceInstance', {'gettext': '%d'}),
				('/Ac/In/0/VrmDeviceInstance', {'gettext': '%d'}),
				('/Ac/In/0/Source', {'gettext': '%d'}),
				('/Ac/In/0/Connected', {'gettext': '%d'}),
				('/Ac/In/1/ServiceName', {'gettext': '%s'}),
				('/Ac/In/1/ServiceType', {'gettext': '%s'}),
				('/Ac/In/1/DeviceInstance', {'gettext': '%d'}),
				('/Ac/In/1/VrmDeviceInstance', {'gettext': '%d'}),
				('/Ac/In/1/Source', {'gettext': '%d'}),
				('/Ac/In/1/Connected', {'gettext': '%d'}),
				('/Ac/In/NumberOfAcInputs', {'gettext': '%d'}),
				# Whether /Ac/SystemSetup/In/N/Type (see set_sources) can be
				# written to adjust the AC input setup.
				('/Ac/SystemSetup/In/Adjustable', {'gettext': '%d'}),
				('/Ac/ActiveIn/GridParallel', {'gettext': '%d'}),
				('/Ac/ActiveIn/FeedbackEnabled', {'gettext': '%d'}),
				('/Ac/ActiveIn/ServiceType', {'gettext': '%s'}),
				('/Ac/HasAcLoads', {'gettext': '%s'}),
		]

	def device_added(self, service, instance, *args):
		# This is only ever called for services starting with
		# com.victronenergy.
		t = service.split('.')[2]
		if t == 'grid':
			self.gridmeters[service] = GridMeter(self._dbusmonitor, service, instance)
			self._set_gridmeter()
		elif t == 'genset':
			self.gensetmeters[service] = AcSource(self._dbusmonitor, service, instance)
			self._set_gensetmeter()
		elif t == 'acsystem':
			self.inverterchargers[service] = InverterCharger(self._dbusmonitor, service, instance)
			self._set_invertercharger()
		elif t == 'charger':
			self.chargers[service] = AcSource(self._dbusmonitor, service, instance)
		elif t in ('inverter', 'evcharger', 'acload', 'heatpump', 'vebus'):
			# If any of the above services exist, we have some kind of AC
			# system.
			self.acloads.add(service)

	def device_removed(self, service, instance):
		if service in self.gridmeters:
			del self.gridmeters[service]
			self._set_gridmeter()
		if service in self.gensetmeters:
			del self.gensetmeters[service]
			self._set_gensetmeter()
		if service in self.inverterchargers:
			del self.inverterchargers[service]
			self._set_invertercharger()
		self.chargers.pop(service, None)

		self.acloads.discard(service)

	def _get_meter(self, meters):
		if meters:
			return sorted(meters.values(), key=lambda x: x.instance)[0]
		return None

	def _set_gridmeter(self):
		self.gridmeter = self._get_meter(self.gridmeters)

	def _set_gensetmeter(self):
		self.gensetmeter = self._get_meter(self.gensetmeters)

	def _set_invertercharger(self):
		self.invertercharger = self._get_meter(self.inverterchargers)

	def ac_feedin_enabled(self):
		return self._dbusmonitor.get_value('com.victronenergy.settings',
			'/Settings/CGwacs/PreventFeedback') == 0

	def input_tree(self, inp, service, instance, typ, active):
		# Historical hackery requires the device instance of vebus
		# on ttyO1 (ie a CCGX) to be zero. Reflect that here even
		# though ideally such hackery must die.
		vrminstance = 0 if service.endswith('.vebus.ttyO1') else instance
		return {
			'/Ac/In/{}/ServiceName'.format(inp): service,
			'/Ac/In/{}/ServiceType'.format(inp):
				service.split('.')[2] if service is not None else None,
			'/Ac/In/{}/DeviceInstance'.format(inp): instance,
			'/Ac/In/{}/VrmDeviceInstance'.format(inp): vrminstance,
			'/Ac/In/{}/Source'.format(inp): typ,
			'/Ac/In/{}/Connected'.format(inp): active
		}

	def _charger_ac_input(self, service):
		""" The AC input of a charger, as {phase: (power, current)}, or None if
		    the charger offers nothing to go on. Chargers that do not measure
		    their AC input power, eg the Skylla IP65 or the VE.Direct chargers,
		    have no AC voltage either. For those, the DC power of all outputs
		    is used as an estimate of the power on L1. """
		get = self._dbusmonitor.get_value
		if any(get(service, f'/Ac/In/{ph}/P') is not None for ph in PHASES):
			return {ph: (get(service, f'/Ac/In/{ph}/P'),
				get(service, f'/Ac/In/{ph}/I')) for ph in PHASES}

		power = None
		for n in range(3):
			v = get(service, f'/Dc/{n}/Voltage')
			i = get(service, f'/Dc/{n}/Current')
			if v is not None and i is not None:
				power = (power or 0) + v * i
		if power is None:
			return None
		return {'L1': (power, get(service, '/Ac/In/L1/I')),
			'L2': (None, None), 'L3': (None, None)}

	@property
	def ac_chargers(self):
		""" The chargers with a known or estimated AC input, lowest instance
		    first, as {service: {phase: (power, current)}}. Their AC input is
		    treated like the AC input of an inverter/charger. """
		result = {}
		for c in sorted(self.chargers.values(), key=lambda x: x.instance):
			if (ac_in := self._charger_ac_input(c.service)) is not None:
				result[c.service] = ac_in
		return result

	@property
	def accharger(self):
		""" The first charger with a known or estimated AC input, if any. """
		service = next(iter(self.ac_chargers), None)
		return None if service is None else self.chargers[service]

	def _metersources(self):
		""" The AC sources to use when there is no inverter/charger, in order.
		    Each meter is paired with its own type before the absent ones are
		    dropped, otherwise a lone genset meter takes the type of the
		    grid. Without any meters, a charger stands in for the grid. """
		sources = [(m, t) for m, t in
			((self.gridmeter, 1), (self.gensetmeter, 2)) if m is not None]
		if not sources and (charger := self.accharger) is not None:
			sources.append((charger, 1))
		return sources

	@property
	def acinput_types(self):
		""" The configured type of each AC input, keyed by input number
		    (1-based): 0=not available, 1=grid, 2=genset, 3=shore. An input
		    that does not exist is absent from the result.

		    Computed on demand rather than read back from the published
		    /Ac/SystemSetup/In/N/Type paths, because a delegate that runs
		    before this one during an update would otherwise see the values
		    of the previous cycle. """
		multi = Multi.instance.multi or self.invertercharger
		if multi is None:
			# Without an inverter/charger nothing is configured; the meters on
			# the bus stand in for the inputs. See update_values below.
			return {n: t for n, (_, t) in enumerate(self._metersources(), 1)}

		# Only two inputs are published; the device may claim more.
		return {i + 1: t for i, t in getattr(multi, 'input_types', ())
			if i < 2 and t in (0, 1, 2, 3)}

	def update_values(self, newvalues):
		multi = Multi.instance.multi or self.invertercharger
		input_count = 0
		newvalues['/Ac/ActiveIn/GridParallel'] = 0
		newvalues['/Ac/ActiveIn/FeedbackEnabled'] = 0
		newvalues['/Ac/HasAcLoads'] = int(len(self.acloads) + len(self.inverterchargers) > 0)
		newvalues['/Ac/SystemSetup/In/Adjustable'] = int(self.adjustable)
		types = self.acinput_types
		for n in (1, 2):
			self._dbusservice[f'/Ac/SystemSetup/In/{n}/Type'] = types.get(n)
		if multi is None:
			# This is a system without an inverter/charger. If there is a
			# grid meter or a genset, we can display that. This works because
			# the meter itself is powered by the grid/genset, so if it shows
			# up on dbus, we can assume it is connected. We assume the first
			# one found is actually active, with grid taking priority.
			# There are no physical AC inputs to number here, so the position
			# in this list is used for the input number as well.
			sources = self._metersources()
			for source, t in sources:
				active = input_count == 0
				newvalues.update(self.input_tree(input_count, source.service, source.instance, t, int(active)))
				if active:
					newvalues['/Ac/ActiveIn/ServiceType'] = source.service.split(".")[2]
				input_count += 1
			newvalues['/Ac/In/NumberOfAcInputs'] = input_count
		else:
			for i, t in getattr(multi, 'input_types', ()):
				if t is None or (not 0 < t < 4): # Input is marked "Not available", or invalid
					continue

				source = self.gridmeter if t in (1, 3) else self.gensetmeter

				active = multi.active_input == i
				if active and t in (1, 3) and multi.gridparallel:
					newvalues['/Ac/ActiveIn/GridParallel'] = 1
					newvalues['/Ac/ActiveIn/FeedbackEnabled'] = int(
						multi.feedback_enabled or self.ac_feedin_enabled())
				if source is None:
					# Use vebus or inverter/charger
					newvalues.update(self.input_tree(input_count, multi.service, multi.instance, t, int(active)))
					if active:
						newvalues['/Ac/ActiveIn/ServiceType'] = multi.service.split(".")[2]
				else:
					newvalues.update(self.input_tree(input_count, source.service, source.instance, t, int(active)))
					if active:
						newvalues['/Ac/ActiveIn/ServiceType'] = source.service.split(".")[2]
				input_count += 1

			newvalues['/Ac/In/NumberOfAcInputs'] = input_count
