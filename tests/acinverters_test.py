#!/usr/bin/env python3
import unittest

# This adapts sys.path to include all relevant packages
import context

# our own packages
from base import TestSystemCalcBase

# Monkey patching for unit tests
import patches

SETTING = '/Settings/SystemSetup/AcSystem/Inverters/{}/Include'

class TestAcInverters(TestSystemCalcBase):
	def __init__(self, methodName='runTest'):
		TestSystemCalcBase.__init__(self, methodName)

	def setUp(self):
		TestSystemCalcBase.setUp(self)
		from delegates.multi import Multi
		Multi.instance.has_onboard_mkx = True

		self._add_device('com.victronenergy.settings',
			values={
				'/Settings/SystemSetup/AcInput1': 1,
				'/Settings/SystemSetup/AcInput2': 2,
			})

	def _add_vebus(self, service, instance, port, ain_p, ain_i, out_p, out_i):
		self._add_device(service,
			product_name='Multi',
			values={
				'/Ac/ActiveIn/L1/P': ain_p,
				'/Ac/ActiveIn/L1/I': ain_i,
				'/Ac/ActiveIn/ActiveInput': 0,
				'/Ac/ActiveIn/Connected': 1,
				'/Ac/NumberOfAcInputs': 2,
				'/Ac/Out/L1/P': out_p,
				'/Ac/Out/L1/I': out_i,
				'/Dc/0/Voltage': 12.25,
				'/Dc/0/Current': -8,
				'/DeviceInstance': instance,
				'/Interfaces/Mk2/Connection': port,
				'/Soc': 53.2,
				'/State': 3,
			})

	def _add_main_and_secondary(self):
		self._add_vebus('com.victronenergy.vebus.ttyS4', 0, '/dev/ttyS4',
			123, 0.6, 100, 0.4)
		self._add_vebus('com.victronenergy.vebus.ttyUSB0', 276, '/dev/ttyUSB0',
			200, 0.9, 150, 0.7)

	def test_secondary_vebus_summed(self):
		self._add_main_and_secondary()
		self._update_values()
		self._check_values({
			'/VebusService': 'com.victronenergy.vebus.ttyS4',
			'/Ac/ActiveIn/Source': 1,
			'/Ac/Grid/L1/Power': 123 + 200,
			'/Ac/Grid/L1/Current': 0.6 + 0.9,
			'/Ac/ConsumptionOnOutput/L1/Power': 100 + 150,
			'/Ac/ConsumptionOnOutput/L1/Current': 0.4 + 0.7,
		})

	def test_secondary_vebus_summed_with_gridmeter(self):
		self._add_main_and_secondary()
		self._add_device('com.victronenergy.grid.ttyUSB1', {
			'/Ac/L1/Power': 1000,
			'/Ac/L1/Current': 4.3,
		})
		self._update_values()
		self._check_values({
			'/Ac/Grid/L1/Power': 1000,
			'/Ac/ConsumptionOnInput/L1/Power': 1000 - 123 - 200,
			'/Ac/ConsumptionOnOutput/L1/Power': 100 + 150,
		})

	def test_secondary_vebus_excluded(self):
		self._add_main_and_secondary()
		self._set_setting(SETTING.format('vebus_276'), 0)
		self._update_values()
		self._check_values({
			'/Ac/Grid/L1/Power': 123,
			'/Ac/Grid/L1/Current': 0.6,
			'/Ac/ConsumptionOnOutput/L1/Power': 100,
			'/Ac/ConsumptionOnOutput/L1/Current': 0.4,
		})

		# And back in again
		self._set_setting(SETTING.format('vebus_276'), 1)
		self._update_values()
		self._check_values({
			'/Ac/Grid/L1/Power': 123 + 200,
			'/Ac/ConsumptionOnOutput/L1/Power': 100 + 150,
		})

	def test_main_vebus_cannot_be_excluded(self):
		self._add_main_and_secondary()
		self._set_setting(SETTING.format('vebus_0'), 0)
		self._update_values()
		self._check_values({
			'/Ac/Grid/L1/Power': 123 + 200,
			'/Ac/ConsumptionOnOutput/L1/Power': 100 + 150,
		})

	def test_disconnected_secondary_vebus_ignored(self):
		self._add_main_and_secondary()
		self._monitor.set_value('com.victronenergy.vebus.ttyUSB0', '/Connected', 0)
		self._update_values()
		self._check_values({
			'/Ac/Grid/L1/Power': 123,
			'/Ac/ConsumptionOnOutput/L1/Power': 100,
		})

	def test_only_usb_vebus_on_onboard_platform(self):
		# Platform with an onboard MK3, but the only VE.Bus system is on
		# USB. There is no main Multi, but AC-out is still counted.
		self._add_vebus('com.victronenergy.vebus.ttyUSB0', 276, '/dev/ttyUSB0',
			200, 0.9, 150, 0.7)
		self._update_values()
		self._check_values({
			'/VebusService': None,
			'/Ac/ConsumptionOnOutput/L1/Power': 150,
			'/Ac/ConsumptionOnOutput/L1/Current': 0.7,
		})

	def test_non_vebus_inverter_excluded(self):
		self._add_vebus('com.victronenergy.vebus.ttyS4', 0, '/dev/ttyS4',
			123, 0.6, 100, 0.4)
		self._add_device('com.victronenergy.inverter.ttyO2',
			product_name='RS Smart',
			values={
				'/Dc/0/Voltage': 48.0,
				'/Dc/0/Current': -3.0,
				'/Ac/Out/L1/V': 230,
				'/Ac/Out/L1/I': 0.5,
				'/Ac/Out/L1/P': 115,
				'/DeviceInstance': 20,
			})
		self._update_values()
		self._check_values({
			'/Ac/ConsumptionOnOutput/L1/Power': 100 + 115,
		})
		dc_system = self._service['/Dc/System/Power']

		self._set_setting(SETTING.format('inverter_20'), 0)
		self._update_values()
		self._check_values({
			'/Ac/ConsumptionOnOutput/L1/Power': 100,
			'/Ac/ConsumptionOnOutput/L1/Current': 0.4,
			# DC side is not affected
			'/Dc/System/Power': dc_system,
		})

if __name__ == '__main__':
	unittest.main()
